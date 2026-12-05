
import json
import os
from datetime import datetime, timedelta, timezone

import boto3


# AWS configuration
REGION = (
    os.environ.get("AWS_REGION")
    or os.environ.get("AWS_DEFAULT_REGION")
    or boto3.Session().region_name
)

MODEL_ID = os.environ["BEDROCK_MODEL_ID"]
REPORT_TOPIC = os.environ["AIOPS_NOTIFICATION_TOPIC_ARN"]

ASG_NAME = os.environ["ASG_NAME"]
ALB_DIM = os.environ["ALB_DIM"]
TARGET_GROUP_DIM = os.environ["TARGET_GROUP_DIM"]


# AWS clients
cloudwatch = boto3.client("cloudwatch", region_name=REGION)
autoscaling = boto3.client("autoscaling", region_name=REGION)
bedrock = boto3.client("bedrock-runtime", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)


def get_metric(namespace, metric_name, dimensions, statistic):
    """Collect one CloudWatch metric for the last 30 minutes."""

    end_time = datetime.now(timezone.utc)
    start_time = end_time - timedelta(minutes=30)

    response = cloudwatch.get_metric_statistics(
        Namespace=namespace,
        MetricName=metric_name,
        Dimensions=dimensions,
        StartTime=start_time,
        EndTime=end_time,
        Period=300,
        Statistics=[statistic]
    )

    datapoints = sorted(
        response.get("Datapoints", []),
        key=lambda point: point["Timestamp"]
    )

    return [
        {
            "time": point["Timestamp"].isoformat(),
            "value": round(point[statistic], 3)
        }
        for point in datapoints
    ]


def get_cpu_metrics():
    """Collect CPU metrics for instances in the Auto Scaling group."""

    response = autoscaling.describe_auto_scaling_groups(
        AutoScalingGroupNames=[ASG_NAME]
    )

    groups = response.get("AutoScalingGroups", [])

    if not groups:
        return []

    instances = groups[0].get("Instances", [])
    cpu_results = []

    for instance in instances:
        instance_id = instance["InstanceId"]

        metrics = get_metric(
            namespace="AWS/EC2",
            metric_name="CPUUtilization",
            dimensions=[
                {
                    "Name": "InstanceId",
                    "Value": instance_id
                }
            ],
            statistic="Average"
        )

        cpu_results.append({
            "instance_id": instance_id,
            "metrics": metrics
        })

    return cpu_results


def collect_metrics():
    """Collect CPU, response time, and HTTP 5XX metrics."""

    cpu = get_cpu_metrics()

    response_time = get_metric(
        namespace="AWS/ApplicationELB",
        metric_name="TargetResponseTime",
        dimensions=[
            {
                "Name": "LoadBalancer",
                "Value": ALB_DIM
            },
            {
                "Name": "TargetGroup",
                "Value": TARGET_GROUP_DIM
            }
        ],
        statistic="Average"
    )

    http_5xx = get_metric(
        namespace="AWS/ApplicationELB",
        metric_name="HTTPCode_Target_5XX_Count",
        dimensions=[
            {
                "Name": "LoadBalancer",
                "Value": ALB_DIM
            },
            {
                "Name": "TargetGroup",
                "Value": TARGET_GROUP_DIM
            }
        ],
        statistic="Sum"
    )

    return {
        "period": "Last 30 minutes",
        "cpu_percent_by_instance": cpu,
        "response_time_seconds": response_time,
        "http_5xx_count": http_5xx
    }


def get_alarm_details(event):
    """Read CloudWatch alarm information from the SNS event."""

    records = event.get("Records", [])

    if not records:
        return {"message": "No SNS alarm details received"}

    message = records[0]["Sns"]["Message"]

    try:
        return json.loads(message)
    except (TypeError, json.JSONDecodeError):
        return {"message": message}


def analyze_with_bedrock(alarm, metrics):
    """Ask Bedrock to diagnose the alarm using collected metrics."""

    with open("/var/task/prompt.md", "r", encoding="utf-8") as file:
        prompt = file.read()

    input_data = {
        "alarm": alarm,
        "metrics": metrics
    }

    response = bedrock.converse(
        modelId=MODEL_ID,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "text": (
                            prompt
                            + "\n\nMONITORING DATA:\n"
                            + json.dumps(input_data, indent=2)
                        )
                    }
                ]
            }
        ],
        inferenceConfig={
            "maxTokens": 1800,
            "temperature": 0.1
        }
    )

    return "".join(
        item["text"]
        for item in response["output"]["message"]["content"]
        if "text" in item
    )


def handler(event, context):
    """Process an alarm, collect metrics, and send the AI report."""

    print("AIDev-AIOps monitoring started")

    alarm = get_alarm_details(event)

    if alarm.get("NewStateValue") not in (None, "ALARM"):
        print("Alarm is not in ALARM state. Skipping.")
        return {
            "statusCode": 200,
            "body": "No active alarm"
        }

    metrics = collect_metrics()

    print("Collected monitoring metrics:")
    print(json.dumps(metrics, indent=2))

    try:
        diagnosis = analyze_with_bedrock(alarm, metrics)

    except Exception as error:
        print(f"Bedrock analysis failed: {error}")

        diagnosis = (
            "AI diagnosis could not be completed.\n\n"
            f"Error: {error}\n\n"
            "Collected CloudWatch metrics:\n"
            + json.dumps(metrics, indent=2)
        )

    alarm_name = alarm.get("AlarmName", "CloudWatch alarm")

    report = (
        "AIDev-AIOps Monitoring Report\n\n"
        f"Alarm: {alarm_name}\n\n"
        "CloudWatch metrics - last 30 minutes:\n"
        f"{json.dumps(metrics, indent=2)}\n\n"
        "Bedrock Analysis:\n"
        f"{diagnosis}\n\n"
        "Human review is required before making infrastructure changes."
    )

    sns.publish(
        TopicArn=REPORT_TOPIC,
        Subject=f"AIDev-AIOps Report: {alarm_name}"[:100],
        Message=report
    )

    print("AI monitoring report sent successfully")

    return {
        "statusCode": 200,
        "body": "Monitoring report sent"
    }
