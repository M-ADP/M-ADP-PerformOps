from pydantic_settings import BaseSettings

from src.common.const.vault import VAULT_ENV_FILE


class _Settings(BaseSettings):
    aws_access_key_id: str
    aws_secret_access_key: str
    aws_default_region: str = "ap-northeast-2"

    class Config:
        env_file = VAULT_ENV_FILE
        env_file_encoding = "utf-8"
        extra = "ignore"


_settings = _Settings()


class BedrockConfig:
    AWS_ACCESS_KEY_ID: str = _settings.aws_access_key_id
    AWS_SECRET_ACCESS_KEY: str = _settings.aws_secret_access_key
    AWS_DEFAULT_REGION: str = _settings.aws_default_region
