#!/usr/bin/env bash
# The GPU instance of the transcription service, from the operator's machine (AGI-162, AGI-164).
# Needs the AWS CLI v2 with credentials (aws configure), ssh and rsync. Settings: stt/gpu.env
# (copy it from stt/gpu.env.example). Also through make: make gpu c=status
#
#   create    create the instance once: g4dn.xlarge, 80 GB disk, stops itself on shutdown
#   deploy    copy stt/ to the instance and install the service (after create, after changes)
#   start     turn it on and wait for "Listo" (model loaded and warm)
#   stop      turn it off now (it also turns itself off: stt/instance/watchdog.py)
#   status    Apagada | Encendiendo | Cargando modelo | Listo | Error | Apagando
#   sessions  each session with its minutes, cost and why it ended (instance on)
#   tunnel    http://localhost:8001 → speaches on the instance, for the agent and the measurements
#   ssh       a shell on the instance
#   budget    monthly budget with email alerts on the actual spend
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
CONFIG="$HERE/gpu.env"
REMOTE_DIR=/opt/agilina-stt
STAGING=agilina-stt-staging
SERVICE_KEYS=(STT_MODEL STT_WARMUP_LANGUAGE STT_NUM_WORKERS STT_BIND STT_IDLE_MINUTES
	STT_STANDBY_MINUTES STT_MAX_MINUTES STT_BOOT_TIMEOUT_MINUTES STT_HOURLY_USD)

die() { echo "gpu.sh: $*" >&2; exit 1; }

case "${1:-help}" in
create | deploy | start | stop | status | sessions | tunnel | ssh | budget) ;;
*)
	sed -n '2,16p' "$0" | sed 's/^# \{0,1\}//'
	exit 0
	;;
esac

[ -f "$CONFIG" ] || die "missing $CONFIG: cp stt/gpu.env.example stt/gpu.env and fill it in"
set -a
# shellcheck disable=SC1090,SC1091  # the operator's own file, from gpu.env.example
. "$CONFIG"
set +a
GPU_SSH_KEY="${GPU_SSH_KEY/#\~/$HOME}"
command -v aws >/dev/null || die "the AWS CLI v2 is needed: https://aws.amazon.com/cli/"

ec2() { aws --region "$GPU_REGION" ec2 "$@"; }

instance_id() {
	ec2 describe-instances \
		--filters "Name=tag:Name,Values=$GPU_NAME" \
		"Name=instance-state-name,Values=pending,running,stopping,stopped" \
		--query 'Reservations[].Instances[].InstanceId' --output text
}

require_instance() {
	local id
	id="$(instance_id)"
	[ -n "$id" ] && [ "$id" != None ] || die "there is no instance named $GPU_NAME: gpu.sh create"
	echo "$id"
}

instance_field() { # instance_field <id> <JMESPath of the instance>
	ec2 describe-instances --instance-ids "$1" \
		--query "Reservations[0].Instances[0].$2" --output text
}

# The public IP changes on every start. The host key does not: HostKeyAlias keeps one entry.
remote() { # remote <ip> <command...>
	local ip="$1"
	shift
	ssh -i "$GPU_SSH_KEY" -o HostKeyAlias="$GPU_NAME" -o StrictHostKeyChecking=accept-new \
		-o ConnectTimeout=5 "ubuntu@$ip" "$@"
}

service_state() { # what the instance says of the service; empty if SSH does not answer yet
	remote "$1" "python3 $REMOTE_DIR/instance/watchdog.py state" 2>/dev/null || true
}

state_of() {
	local id ec2_state ip state
	id="$1"
	ec2_state="$(instance_field "$id" State.Name)"
	case "$ec2_state" in
	stopped) echo Apagada ;;
	pending) echo Encendiendo ;;
	stopping | shutting-down) echo Apagando ;;
	running)
		ip="$(instance_field "$id" PublicIpAddress)"
		state="$(service_state "$ip")"
		echo "${state:-Encendiendo}"
		;;
	*) echo "$ec2_state" ;;
	esac
}

wait_ready() { # prints every state change with the seconds since the start order
	local id="$1" started last="" state
	started=$(date +%s)
	while true; do
		state="$(state_of "$id")"
		if [ "$state" != "$last" ]; then
			echo "$(($(date +%s) - started)) s  $state"
			last="$state"
		fi
		case "$state" in
		Listo) return 0 ;;
		Error | Apagada | Apagando) die "the service did not get ready: gpu.sh ssh, journalctl -u agilina-stt" ;;
		esac
		[ $(($(date +%s) - started)) -lt 1200 ] || die "not ready after 20 minutes"
		sleep 5
	done
}

cmd_create() {
	[ -z "$(instance_id)" ] || die "$GPU_NAME already exists: gpu.sh start"
	[ -n "$GPU_KEY_NAME" ] && [ -n "$GPU_SSH_CIDR" ] || die "fill GPU_KEY_NAME and GPU_SSH_CIDR in $CONFIG"

	local ami="${GPU_AMI_ID:-}"
	if [ -z "$ami" ]; then
		ami="$(ec2 describe-images --owners amazon \
			--filters "Name=name,Values=Deep Learning Base AMI with Single CUDA (Ubuntu 24.04)*" \
			"Name=architecture,Values=x86_64" "Name=state,Values=available" \
			--query 'sort_by(Images,&CreationDate)[-1].ImageId' --output text)"
		[ -n "$ami" ] && [ "$ami" != None ] || die "no Deep Learning Base AMI found: set GPU_AMI_ID"
	fi
	local root_device
	root_device="$(ec2 describe-images --image-ids "$ami" --query 'Images[0].RootDeviceName' --output text)"
	echo "AMI $ami ($(ec2 describe-images --image-ids "$ami" --query 'Images[0].Name' --output text))"

	local group
	group="$(ec2 describe-security-groups --filters "Name=group-name,Values=$GPU_NAME" \
		--query 'SecurityGroups[0].GroupId' --output text)"
	if [ -z "$group" ] || [ "$group" = None ]; then
		group="$(ec2 create-security-group --group-name "$GPU_NAME" \
			--description "Agilina transcription GPU: SSH from the operator only" \
			--query GroupId --output text)"
		ec2 authorize-security-group-ingress --group-id "$group" \
			--protocol tcp --port 22 --cidr "$GPU_SSH_CIDR" >/dev/null
		echo "Security group $group: SSH from $GPU_SSH_CIDR only; speaches is not exposed"
	fi

	local id
	id="$(ec2 run-instances --image-id "$ami" --instance-type "$GPU_INSTANCE_TYPE" \
		--key-name "$GPU_KEY_NAME" --security-group-ids "$group" \
		--block-device-mappings "DeviceName=$root_device,Ebs={VolumeSize=$GPU_DISK_GB,VolumeType=gp3,DeleteOnTermination=true}" \
		--instance-initiated-shutdown-behavior stop \
		--metadata-options HttpTokens=required \
		--tag-specifications \
		"ResourceType=instance,Tags=[{Key=Name,Value=$GPU_NAME},{Key=agilina:component,Value=stt}]" \
		"ResourceType=volume,Tags=[{Key=Name,Value=$GPU_NAME},{Key=agilina:component,Value=stt}]" \
		--query 'Instances[0].InstanceId' --output text)"
	echo "Instance $id created; waiting for it to run..."
	ec2 wait instance-running --instance-ids "$id"
	echo "Running at $(instance_field "$id" PublicIpAddress). Next: gpu.sh deploy (give SSH a minute)."
}

cmd_deploy() {
	local id ip
	id="$(require_instance)"
	[ "$(instance_field "$id" State.Name)" = running ] || die "the instance is off: gpu.sh start first"
	ip="$(instance_field "$id" PublicIpAddress)"

	remote "$ip" "nvidia-smi --query-gpu=name,driver_version --format=csv,noheader && docker compose version" ||
		die "the instance has no visible GPU or no Docker Compose"

	local env_file
	env_file="$(mktemp)"
	for key in "${SERVICE_KEYS[@]}"; do echo "$key=${!key:-}"; done >"$env_file"

	rsync -az --delete -e "ssh -i $GPU_SSH_KEY -o HostKeyAlias=$GPU_NAME -o StrictHostKeyChecking=accept-new" \
		"$HERE/compose.gpu.yml" "$HERE/warmup.py" "$HERE/warmup.wav" "$HERE/instance" \
		"ubuntu@$ip:$STAGING/"
	rsync -az -e "ssh -i $GPU_SSH_KEY -o HostKeyAlias=$GPU_NAME" "$env_file" "ubuntu@$ip:$STAGING/stt.env"
	rm -f "$env_file"

	remote "$ip" "set -e
		sudo mkdir -p $REMOTE_DIR
		sudo rsync -a --delete --exclude stt.env ~/$STAGING/ $REMOTE_DIR/
		sudo install -m 600 ~/$STAGING/stt.env $REMOTE_DIR/stt.env
		sudo install -m 644 $REMOTE_DIR/instance/*.service $REMOTE_DIR/instance/*.timer /etc/systemd/system/
		sudo systemctl daemon-reload
		sudo systemctl enable agilina-stt.service agilina-stt-idle.timer
		sudo systemctl start agilina-stt-idle.timer
		sudo systemctl restart --no-block agilina-stt.service"
	echo "Deployed to $REMOTE_DIR. The first time it downloads the image and the model:"
	wait_ready "$id"
}

cmd_start() {
	local id
	id="$(require_instance)"
	ec2 start-instances --instance-ids "$id" >/dev/null
	echo "Starting $id (billed from now on until it stops)."
	wait_ready "$id"
	echo "Ready at $(instance_field "$id" PublicIpAddress). For the agent or the measurements: gpu.sh tunnel"
}

cmd_stop() {
	local id
	id="$(require_instance)"
	ec2 stop-instances --instance-ids "$id" >/dev/null
	echo "Stopping $id..."
	ec2 wait instance-stopped --instance-ids "$id"
	echo "Apagada. The session and its cost are in gpu.sh sessions on the next start."
}

cmd_status() {
	local id
	id="$(require_instance)"
	echo "$(state_of "$id")  ($id, $GPU_INSTANCE_TYPE, $GPU_REGION, last start $(instance_field "$id" LaunchTime))"
}

cmd_sessions() {
	local id
	id="$(require_instance)"
	[ "$(instance_field "$id" State.Name)" = running ] || die "the history lives on the instance: gpu.sh start"
	remote "$(instance_field "$id" PublicIpAddress)" \
		"test -f /var/lib/agilina-stt/sessions.csv && column -s, -t /var/lib/agilina-stt/sessions.csv || echo 'No session recorded yet.'"
}

cmd_tunnel() {
	local id port="${STT_LOCAL_PORT:-8001}"
	id="$(require_instance)"
	echo "speaches of the instance at http://localhost:$port (Ctrl+C closes the tunnel)."
	echo "Agent: AGILINA_STT_URL=http://localhost:$port and AGILINA_STT_MODEL=$STT_MODEL"
	ssh -i "$GPU_SSH_KEY" -o HostKeyAlias="$GPU_NAME" -N -L "$port:127.0.0.1:8000" \
		"ubuntu@$(instance_field "$id" PublicIpAddress)"
}

cmd_ssh() {
	local id
	id="$(require_instance)"
	remote "$(instance_field "$id" PublicIpAddress)"
}

cmd_budget() {
	[ -n "${GPU_ALERT_EMAIL:-}" ] || die "fill GPU_ALERT_EMAIL in $CONFIG"
	local account budget_name="$GPU_NAME-monthly"
	account="$(aws sts get-caller-identity --query Account --output text)"
	local budget="{\"BudgetName\":\"$budget_name\",\"BudgetLimit\":{\"Amount\":\"$GPU_BUDGET_USD\",\"Unit\":\"USD\"},\"TimeUnit\":\"MONTHLY\",\"BudgetType\":\"COST\"}"
	if aws budgets describe-budget --account-id "$account" --budget-name "$budget_name" >/dev/null 2>&1; then
		aws budgets update-budget --account-id "$account" --new-budget "$budget"
		echo "Budget $budget_name updated to USD $GPU_BUDGET_USD a month."
		return
	fi
	local alerts=() threshold
	for threshold in 50 80 100; do
		alerts+=("{\"Notification\":{\"NotificationType\":\"ACTUAL\",\"ComparisonOperator\":\"GREATER_THAN\",\"Threshold\":$threshold,\"ThresholdType\":\"PERCENTAGE\"},\"Subscribers\":[{\"SubscriptionType\":\"EMAIL\",\"Address\":\"$GPU_ALERT_EMAIL\"}]}")
	done
	aws budgets create-budget --account-id "$account" --budget "$budget" \
		--notifications-with-subscribers "[$(IFS=,; echo "${alerts[*]}")]"
	echo "Budget $budget_name: USD $GPU_BUDGET_USD a month, emails to $GPU_ALERT_EMAIL at 50, 80 and 100 % of the actual spend."
}

"cmd_$1"
