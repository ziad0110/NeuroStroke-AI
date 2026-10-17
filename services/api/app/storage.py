import boto3
from botocore.exceptions import ClientError

from .config import settings


class PrivateStorage:
    def __init__(self):
        self.cfg = settings()
        self.root = self.cfg.storage_root.resolve()

    def path(self, key):
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root) or target == self.root:
            raise ValueError("Invalid storage key")
        return target

    def client(self):
        return boto3.client(
            "s3",
            endpoint_url=self.cfg.s3_endpoint,
            aws_access_key_id=self.cfg.s3_access_key,
            aws_secret_access_key=self.cfg.s3_secret_key,
        )

    def prepare(self):
        if self.cfg.storage_backend == "s3":
            client = self.client()
            try:
                client.head_bucket(Bucket=self.cfg.s3_bucket)
            except ClientError as exc:
                if exc.response["Error"]["Code"] not in ("404", "NoSuchBucket"):
                    raise
                client.create_bucket(Bucket=self.cfg.s3_bucket)
            # No public policy is created.
        else:
            self.root.mkdir(parents=True, exist_ok=True)

    def put(self, key, content):
        self.path(key)  # validate even when using S3
        if self.cfg.storage_backend == "s3":
            self.client().put_object(
                Bucket=self.cfg.s3_bucket, Key=key, Body=content, ContentType="application/octet-stream"
            )
        else:
            path = self.path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

    def get(self, key):
        self.path(key)
        if self.cfg.storage_backend == "s3":
            return self.client().get_object(Bucket=self.cfg.s3_bucket, Key=key)["Body"].read()
        return self.path(key).read_bytes()

    def delete(self, key):
        self.path(key)
        if self.cfg.storage_backend == "s3":
            self.client().delete_object(Bucket=self.cfg.s3_bucket, Key=key)
        else:
            self.path(key).unlink(missing_ok=True)

    def check(self):
        if self.cfg.storage_backend == "s3":
            self.client().head_bucket(Bucket=self.cfg.s3_bucket)
        elif not self.root.is_dir():
            raise RuntimeError("Private storage is unavailable")


storage = PrivateStorage()
