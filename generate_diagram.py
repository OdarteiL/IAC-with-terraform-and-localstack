from diagrams import Diagram, Cluster, Edge
from diagrams.aws.compute import Lambda
from diagrams.aws.storage import S3
from diagrams.aws.network import VPC, PublicSubnet
from diagrams.aws.security import IAMRole
from diagrams.aws.database import Dynamodb
from diagrams.onprem.iac import Terraform
from diagrams.onprem.container import Docker

with Diagram(
    "Terraform + LocalStack Architecture",
    filename="architecture",
    outformat="png",
    show=False,
    direction="LR"
):
    tflocal = Terraform("tflocal\n(CLI)")

    with Cluster("Docker"):
        localstack = Docker("LocalStack\nlocalhost:4566")

    with Cluster("Terraform State (S3 Backend)"):
        state_bucket = S3("tf-state-bucket")
        lock_table = Dynamodb("tf-state-lock")
        state_bucket - Edge(style="dashed", label="lock") - lock_table

    with Cluster("Deployed Infrastructure"):
        app_bucket = S3("my-app-bucket-local")

        with Cluster("IAM"):
            role = IAMRole("lambda-exec-role")

        with Cluster("VPC  10.0.0.0/16"):
            subnet = PublicSubnet("public-subnet\n10.0.1.0/24")

        fn = Lambda("my-function\n(Python 3.11)")
        role >> Edge(label="executes") >> fn

    tflocal >> Edge(label="API calls") >> localstack
    localstack >> state_bucket
    localstack >> [app_bucket, role, fn, subnet]
