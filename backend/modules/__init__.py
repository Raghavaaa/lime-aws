"""
Secure Module Loader
Loads modules from AWS S3 at runtime.
DO NOT MODIFY - Modules are managed by admin.
"""
import os
import sys
import logging
import tempfile
import zipfile
import importlib.util
import shutil

logger = logging.getLogger(__name__)

# Configuration from environment
AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")

_loaded_modules = {}
_temp_dir = None
_secrets_cache = None


def _get_secrets():
    """Load secrets from AWS Secrets Manager."""
    global _secrets_cache

    if _secrets_cache is not None:
        return _secrets_cache

    secret_name = os.getenv("MODULE_SECRET_NAME", "MODULE_LOADER_SECRET")

    if not secret_name:
        return None

    try:
        import boto3
        import json

        client = boto3.client('secretsmanager', region_name=AWS_REGION)
        response = client.get_secret_value(SecretId=secret_name)
        _secrets_cache = json.loads(response['SecretString'])
        return _secrets_cache
    except Exception as e:
        logger.warning(f"Could not load secrets: {e}")
        return None


def _load_from_s3(module_name: str):
    """Load a module zip from S3 bucket and extract it."""
    global _temp_dir

    secrets = _get_secrets()
    if not secrets:
        return None

    bucket = secrets.get("MODULES_BUCKET")
    if not bucket:
        logger.error("MODULES_BUCKET not found in secrets")
        return None

    try:
        import boto3

        s3 = boto3.client(
            's3',
            region_name=secrets.get("AWS_REGION", AWS_REGION),
            aws_access_key_id=secrets.get("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=secrets.get("AWS_SECRET_ACCESS_KEY")
        )

        if _temp_dir is None:
            _temp_dir = tempfile.mkdtemp(prefix="secure_modules_")
            # Add to Python path
            if _temp_dir not in sys.path:
                sys.path.insert(0, _temp_dir)

        # Download zip file
        zip_path = os.path.join(_temp_dir, f"{module_name}.zip")
        s3_key = f"modules/{module_name}.zip"

        logger.info(f"Downloading {s3_key} from S3...")
        s3.download_file(bucket, s3_key, zip_path)

        # Extract zip
        module_path = os.path.join(_temp_dir, module_name)
        if os.path.exists(module_path):
            shutil.rmtree(module_path)

        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(_temp_dir)

        # Clean up zip file
        os.remove(zip_path)

        # Import the module
        spec = importlib.util.spec_from_file_location(
            module_name,
            os.path.join(module_path, "__init__.py"),
            submodule_search_locations=[module_path]
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module
        spec.loader.exec_module(module)

        logger.info(f"Loaded {module_name} from secure storage")
        return module

    except Exception as e:
        logger.warning(f"Could not load {module_name} from S3: {e}")
        return None


def _load_module(module_name: str):
    """Load module from S3, fallback to local stub."""
    if module_name in _loaded_modules:
        return _loaded_modules[module_name]

    # Try S3 first
    module = _load_from_s3(module_name)

    # Fallback to local stub
    if module is None:
        try:
            module = importlib.import_module(f".{module_name}", package="modules")
            logger.info(f"Loaded {module_name} stub (limited functionality)")
        except ImportError as e:
            logger.error(f"Failed to load {module_name}: {e}")
            return None

    _loaded_modules[module_name] = module
    return module


class _ModuleProxy:
    """Lazy-loading proxy for modules."""

    def __init__(self, name):
        self._name = name
        self._module = None

    def _load(self):
        if self._module is None:
            self._module = _load_module(self._name)
        return self._module

    def __getattr__(self, attr):
        module = self._load()
        if module is None:
            raise ImportError(f"Module {self._name} not available. Contact admin.")
        return getattr(module, attr)


# Export module proxies - lazy loaded on first access
consultation_engine = _ModuleProxy("consultation_engine")
jikr = _ModuleProxy("jikr")
judgment_discussion = _ModuleProxy("judgment_discussion")
research_3 = _ModuleProxy("research_3")
research_engine = _ModuleProxy("research_engine")
research_gen = _ModuleProxy("research_gen")
factual_research = _ModuleProxy("factual_research")
property_opinion_3 = _ModuleProxy("property_opinion_3")
