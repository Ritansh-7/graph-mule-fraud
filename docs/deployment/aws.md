# AWS deployment boundary

The repository includes a Kinesis publisher and a Terraform foundation for an encrypted S3 data bucket, Kinesis stream, Glue catalog, Athena workgroup, ECR repository, and CloudWatch log group. Terraform is opt-in and defaults to planning zero resources. It has not been applied.

No AWS resources were created in this implementation. An apply can incur ongoing charges, and the original project requirements explicitly reserve cloud operations for separate cost review and approval. Before deployment, decide region and data residency, estimate resource costs, supply account-specific unique names, configure private networking/IAM, and review the plan. Do not use real payment data.

The Kinesis adapter sends one event through `PutRecord`, which provides per-shard sequencing; partition-key choice controls shard placement. The local queue remains the default for development. See the [Kinesis PutRecord API](https://docs.aws.amazon.com/kinesis/latest/APIReference/API_PutRecord.html).

The GNN layers use PyTorch Geometric `SAGEConv` and `GATConv`; see the [SAGEConv API](https://pytorch-geometric.readthedocs.io/en/latest/generated/torch_geometric.nn.conv.SAGEConv.html) and [GATConv API](https://pytorch-geometric.readthedocs.io/en/latest/generated/torch_geometric.nn.conv.GATConv.html). FastAPI process/worker deployment tradeoffs are described in its [deployment concepts](https://fastapi.tiangolo.com/deployment/concepts/).

Still requiring account-specific work before a production-style AWS deployment: VPC/private subnets, ECS service and load balancer, RDS PostgreSQL, Neptune graph persistence, SageMaker decision, IAM least-privilege review, Secrets Manager values, CloudWatch alarms, cost budget, and cleanup verification. The Terraform foundation is not a production deployment by itself.
