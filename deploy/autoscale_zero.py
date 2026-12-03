"""요청이 없으면 엔드포인트 인스턴스를 0대로 줄이고, 요청이 들어오면 1대로 켜는 설정 (AWS 문서의 비동기 추론 0대 축소 방식)."""
import boto3

REGION, ENDPOINT = "ap-northeast-2", "neuro-mrxct-async"
RID = f"endpoint/{ENDPOINT}/variant/AllTraffic"
aas = boto3.client("application-autoscaling", region_name=REGION)
cw = boto3.client("cloudwatch", region_name=REGION)

aas.register_scalable_target(ServiceNamespace="sagemaker", ResourceId=RID,
                             ScalableDimension="sagemaker:variant:DesiredInstanceCount", MinCapacity=0, MaxCapacity=1)
# 쌓인 요청이 없으면 줄인다 (기본 축소 대기 약 15분)
aas.put_scaling_policy(PolicyName=f"{ENDPOINT}-backlog", ServiceNamespace="sagemaker", ResourceId=RID,
                       ScalableDimension="sagemaker:variant:DesiredInstanceCount", PolicyType="TargetTrackingScaling",
                       TargetTrackingScalingPolicyConfiguration={
                           "TargetValue": 1.0, "ScaleInCooldown": 600, "ScaleOutCooldown": 60,
                           "CustomizedMetricSpecification": {"MetricName": "ApproximateBacklogSizePerInstance", "Namespace": "AWS/SageMaker",
                                                             "Dimensions": [{"Name": "EndpointName", "Value": ENDPOINT}], "Statistic": "Average"}})
# 0대일 때 요청이 들어오면 1대 켠다
step = aas.put_scaling_policy(PolicyName=f"{ENDPOINT}-from-zero", ServiceNamespace="sagemaker", ResourceId=RID,
                              ScalableDimension="sagemaker:variant:DesiredInstanceCount", PolicyType="StepScaling",
                              StepScalingPolicyConfiguration={"AdjustmentType": "ChangeInCapacity", "MetricAggregationType": "Average",
                                                              "Cooldown": 60, "StepAdjustments": [{"MetricIntervalLowerBound": 0, "ScalingAdjustment": 1}]})
cw.put_metric_alarm(AlarmName=f"{ENDPOINT}-has-backlog-without-capacity", MetricName="HasBacklogWithoutCapacity", Namespace="AWS/SageMaker",
                    Statistic="Average", EvaluationPeriods=2, DatapointsToAlarm=2, Threshold=1, ComparisonOperator="GreaterThanOrEqualToThreshold",
                    TreatMissingData="missing", Dimensions=[{"Name": "EndpointName", "Value": ENDPOINT}], Period=60,
                    AlarmActions=[step["PolicyARN"]])
print("자동 확장 설정 완료: 최소 0대 · 최대 1대")
