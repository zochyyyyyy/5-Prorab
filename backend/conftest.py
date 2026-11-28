from app.core.config import Settings

# Tests never read the developer's .env (API keys, local paths): only defaults + explicit values.
Settings.model_config["env_file"] = None
