"""
Tenant Storage - Scoped Filesystem and MinIO/S3
================================================

All storage paths are scoped to: tenants/{clerk_user_id}/clients/{client_id}/

Key Features:
1. Path validation prevents cross-tenant access
2. MinIO bucket isolation
3. Migration from legacy paths
4. Quota enforcement per tenant

Usage:
    from tenant_isolation import get_tenant_storage

    storage = await get_tenant_storage()
    path = storage.get_client_path(client_id, "documents/contract.pdf")
    await storage.save_file(path, content)
"""

import os
import hashlib
import shutil
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any, List, BinaryIO, Union
from dataclasses import dataclass

from .tenant_context import get_current_tenant, TenantContext
from .runtime_guard import get_runtime_guard

# Try to import MinIO client
try:
    from minio import Minio
    from minio.error import S3Error
    MINIO_AVAILABLE = True
except ImportError:
    MINIO_AVAILABLE = False
    Minio = None



logger = logging.getLogger(__name__)


class TenantStorageError(Exception):
    """Raised when tenant storage operation fails."""
    pass


class CrossTenantAccessError(TenantStorageError):
    """Raised when cross-tenant access is attempted."""
    pass


@dataclass
class StorageQuota:
    """Storage quota configuration."""
    max_bytes: int = 1024 * 1024 * 1024  # 1GB default
    max_files: int = 10000
    max_file_size: int = 100 * 1024 * 1024  # 100MB per file


class TenantStorage:
    """
    Tenant-scoped storage manager.

    Supports both local filesystem and MinIO/S3.
    All paths are scoped to: tenants/{clerk_user_id}/
    """

    # Base storage path
    DEFAULT_BASE_PATH = "./storage"

    def __init__(
        self,
        tenant: TenantContext,
        base_path: Optional[str] = None,
        minio_client: Optional['Minio'] = None,
        minio_bucket: Optional[str] = None,
        quota: Optional[StorageQuota] = None
    ):
        """
        Initialize tenant storage.

        Args:
            tenant: Tenant context
            base_path: Base path for local storage
            minio_client: Optional MinIO client for S3 storage
            minio_bucket: MinIO bucket name
            quota: Storage quota configuration
        """
        self.tenant = tenant
        self.base_path = Path(base_path or os.getenv("STORAGE_BASE_PATH", self.DEFAULT_BASE_PATH))
        self.minio_client = minio_client
        self.minio_bucket = minio_bucket or os.getenv("MINIO_BUCKET", "legalindia")
        self.quota = quota or StorageQuota()
        self._guard = get_runtime_guard()

        # Tenant-specific paths
        self.tenant_path = self.base_path / "tenants" / tenant.clerk_user_id

    # =========================================================================
    # Path Validation
    # =========================================================================

    def _validate_path(self, path: Union[str, Path]) -> Path:
        """
        Validate that path is within tenant scope.

        Prevents path traversal attacks and cross-tenant access.

        Args:
            path: Path to validate

        Returns:
            Resolved path

        Raises:
            CrossTenantAccessError: If path escapes tenant scope
        """
        if isinstance(path, str):
            path = Path(path)

        # Resolve to absolute path
        if path.is_absolute():
            resolved = path.resolve()
        else:
            resolved = (self.tenant_path / path).resolve()

        # Ensure path is within tenant scope
        try:
            resolved.relative_to(self.tenant_path.resolve())
        except ValueError:
            raise CrossTenantAccessError(
                f"Path '{path}' escapes tenant scope. "
                f"All paths must be within 'tenants/{self.tenant.clerk_user_id}/'"
            )

        return resolved

    def _validate_minio_key(self, key: str) -> str:
        """
        Validate MinIO/S3 key is within tenant scope.

        Args:
            key: S3 object key

        Returns:
            Validated key

        Raises:
            CrossTenantAccessError: If key escapes tenant scope
        """
        prefix = f"tenants/{self.tenant.clerk_user_id}/"

        # Normalize key
        key = key.lstrip("/")

        # Check if key starts with tenant prefix
        if not key.startswith(prefix):
            # Might be a relative key - add prefix
            if ".." in key:
                raise CrossTenantAccessError(
                    f"Invalid key '{key}': Path traversal not allowed"
                )
            key = prefix + key

        # Double-check no traversal
        if ".." in key:
            raise CrossTenantAccessError(
                f"Invalid key '{key}': Path traversal not allowed"
            )

        return key

    # =========================================================================
    # Path Generation
    # =========================================================================

    def get_tenant_root(self) -> Path:
        """Get the tenant's root storage path."""
        return self.tenant_path

    def get_client_path(self, client_id: str, *parts: str) -> Path:
        """
        Get path for a client's storage.

        Args:
            client_id: Client identifier
            *parts: Additional path components

        Returns:
            Full path: tenants/{clerk_user_id}/clients/{client_id}/...
        """
        path = self.tenant_path / "clients" / client_id
        for part in parts:
            path = path / part
        return self._validate_path(path)

    def get_workspace_path(self, workspace_name: str, *parts: str) -> Path:
        """
        Get path for a workspace.

        Args:
            workspace_name: Workspace name
            *parts: Additional path components

        Returns:
            Full path: tenants/{clerk_user_id}/workspaces/{workspace_name}/...
        """
        path = self.tenant_path / "workspaces" / workspace_name
        for part in parts:
            path = path / part
        return self._validate_path(path)

    def get_temp_path(self, *parts: str) -> Path:
        """
        Get path for temporary files.

        Args:
            *parts: Path components

        Returns:
            Full path: tenants/{clerk_user_id}/temp/...
        """
        path = self.tenant_path / "temp"
        for part in parts:
            path = path / part
        return self._validate_path(path)

    # =========================================================================
    # Local Filesystem Operations
    # =========================================================================

    async def save_file(
        self,
        path: Union[str, Path],
        content: Union[bytes, BinaryIO],
        create_dirs: bool = True
    ) -> Dict[str, Any]:
        """
        Save a file to local storage.

        Args:
            path: File path (will be scoped to tenant)
            content: File content
            create_dirs: Whether to create parent directories

        Returns:
            File metadata
        """
        resolved_path = self._validate_path(path)

        # Check quota
        if isinstance(content, bytes):
            size = len(content)
        else:
            # Get size from file-like object
            current_pos = content.tell()
            content.seek(0, 2)  # Seek to end
            size = content.tell()
            content.seek(current_pos)  # Seek back

        if size > self.quota.max_file_size:
            raise TenantStorageError(
                f"File size {size} exceeds maximum {self.quota.max_file_size}"
            )

        await self._check_quota(size)

        # Create directories if needed
        if create_dirs:
            resolved_path.parent.mkdir(parents=True, exist_ok=True)

        # Write file
        if isinstance(content, bytes):
            resolved_path.write_bytes(content)
        else:
            with open(resolved_path, 'wb') as f:
                shutil.copyfileobj(content, f)

        # Calculate hash
        file_hash = hashlib.sha256(
            resolved_path.read_bytes()
        ).hexdigest()

        metadata = {
            "path": str(resolved_path.relative_to(self.base_path)),
            "size": size,
            "hash": file_hash,
            "created_at": datetime.utcnow().isoformat(),
            "tenant_id": self.tenant.clerk_user_id,
        }

        logger.debug(f"File saved: tenant={self.tenant.clerk_user_id} path={path} size={size}")

        return metadata

    async def read_file(self, path: Union[str, Path]) -> bytes:
        """
        Read a file from local storage.

        Args:
            path: File path

        Returns:
            File content
        """
        resolved_path = self._validate_path(path)

        if not resolved_path.exists():
            raise TenantStorageError(f"File not found: {path}")

        return resolved_path.read_bytes()

    async def delete_file(self, path: Union[str, Path]) -> bool:
        """
        Delete a file from local storage.

        Args:
            path: File path

        Returns:
            True if deleted
        """
        resolved_path = self._validate_path(path)

        if not resolved_path.exists():
            return False

        resolved_path.unlink()

        logger.debug(f"File deleted: tenant={self.tenant.clerk_user_id} path={path}")

        return True

    async def list_files(
        self,
        path: Union[str, Path] = "",
        pattern: str = "*",
        recursive: bool = False
    ) -> List[Dict[str, Any]]:
        """
        List files in a directory.

        Args:
            path: Directory path
            pattern: Glob pattern
            recursive: Whether to search recursively

        Returns:
            List of file metadata
        """
        resolved_path = self._validate_path(path)

        if not resolved_path.exists():
            return []

        files = []
        if recursive:
            matches = resolved_path.rglob(pattern)
        else:
            matches = resolved_path.glob(pattern)

        for file_path in matches:
            if file_path.is_file():
                stat = file_path.stat()
                files.append({
                    "path": str(file_path.relative_to(self.base_path)),
                    "name": file_path.name,
                    "size": stat.st_size,
                    "modified_at": datetime.fromtimestamp(stat.st_mtime).isoformat(),
                })

        return files

    async def file_exists(self, path: Union[str, Path]) -> bool:
        """Check if file exists."""
        try:
            resolved_path = self._validate_path(path)
            return resolved_path.exists()
        except CrossTenantAccessError:
            return False

    # =========================================================================
    # MinIO/S3 Operations
    # =========================================================================

    async def minio_save(
        self,
        key: str,
        content: Union[bytes, BinaryIO],
        content_type: str = "application/octet-stream"
    ) -> Dict[str, Any]:
        """
        Save an object to MinIO/S3.

        Args:
            key: Object key (will be scoped to tenant)
            content: Object content
            content_type: MIME type

        Returns:
            Object metadata
        """
        if not MINIO_AVAILABLE or not self.minio_client:
            raise TenantStorageError("MinIO client not available")

        validated_key = self._validate_minio_key(key)

        # Get size
        if isinstance(content, bytes):
            size = len(content)
            from io import BytesIO
            content = BytesIO(content)
        else:
            current_pos = content.tell()
            content.seek(0, 2)
            size = content.tell()
            content.seek(current_pos)

        if size > self.quota.max_file_size:
            raise TenantStorageError(
                f"File size {size} exceeds maximum {self.quota.max_file_size}"
            )

        try:
            result = self.minio_client.put_object(
                self.minio_bucket,
                validated_key,
                content,
                size,
                content_type=content_type,
            )

            metadata = {
                "bucket": self.minio_bucket,
                "key": validated_key,
                "size": size,
                "etag": result.etag,
                "version_id": result.version_id,
                "created_at": datetime.utcnow().isoformat(),
                "tenant_id": self.tenant.clerk_user_id,
            }

            logger.debug(f"MinIO object saved: tenant={self.tenant.clerk_user_id} key={validated_key}")

            return metadata

        except S3Error as e:
            raise TenantStorageError(f"MinIO error: {e}")

    async def minio_read(self, key: str) -> bytes:
        """
        Read an object from MinIO/S3.

        Args:
            key: Object key

        Returns:
            Object content
        """
        if not MINIO_AVAILABLE or not self.minio_client:
            raise TenantStorageError("MinIO client not available")

        validated_key = self._validate_minio_key(key)

        try:
            response = self.minio_client.get_object(
                self.minio_bucket,
                validated_key
            )
            return response.read()
        except S3Error as e:
            raise TenantStorageError(f"MinIO error: {e}")
        finally:
            if 'response' in locals():
                response.close()
                response.release_conn()

    async def minio_delete(self, key: str) -> bool:
        """
        Delete an object from MinIO/S3.

        Args:
            key: Object key

        Returns:
            True if deleted
        """
        if not MINIO_AVAILABLE or not self.minio_client:
            raise TenantStorageError("MinIO client not available")

        validated_key = self._validate_minio_key(key)

        try:
            self.minio_client.remove_object(
                self.minio_bucket,
                validated_key
            )

            logger.debug(f"MinIO object deleted: tenant={self.tenant.clerk_user_id} key={validated_key}")

            return True
        except S3Error as e:
            raise TenantStorageError(f"MinIO error: {e}")

    async def minio_list(self, prefix: str = "") -> List[Dict[str, Any]]:
        """
        List objects in MinIO/S3 bucket.

        Args:
            prefix: Key prefix filter

        Returns:
            List of object metadata
        """
        if not MINIO_AVAILABLE or not self.minio_client:
            raise TenantStorageError("MinIO client not available")

        validated_prefix = self._validate_minio_key(prefix)

        try:
            objects = self.minio_client.list_objects(
                self.minio_bucket,
                prefix=validated_prefix,
                recursive=True
            )

            return [
                {
                    "key": obj.object_name,
                    "size": obj.size,
                    "modified_at": obj.last_modified.isoformat() if obj.last_modified else None,
                    "etag": obj.etag,
                }
                for obj in objects
            ]
        except S3Error as e:
            raise TenantStorageError(f"MinIO error: {e}")

    # =========================================================================
    # Quota and Stats
    # =========================================================================

    async def _check_quota(self, additional_bytes: int) -> None:
        """Check if tenant has quota for additional storage."""
        stats = await self.get_storage_stats()

        if stats["total_bytes"] + additional_bytes > self.quota.max_bytes:
            raise TenantStorageError(
                f"Storage quota exceeded. Used: {stats['total_bytes']}, "
                f"Max: {self.quota.max_bytes}, Requested: {additional_bytes}"
            )

        if stats["total_files"] + 1 > self.quota.max_files:
            raise TenantStorageError(
                f"File count quota exceeded. Count: {stats['total_files']}, "
                f"Max: {self.quota.max_files}"
            )

    async def get_storage_stats(self) -> Dict[str, Any]:
        """Get storage statistics for this tenant."""
        stats = {
            "total_bytes": 0,
            "total_files": 0,
            "by_directory": {},
        }

        if not self.tenant_path.exists():
            return stats

        for file_path in self.tenant_path.rglob("*"):
            if file_path.is_file():
                size = file_path.stat().st_size
                stats["total_bytes"] += size
                stats["total_files"] += 1

                # Track by top-level directory
                try:
                    rel_path = file_path.relative_to(self.tenant_path)
                    top_dir = rel_path.parts[0] if rel_path.parts else "root"
                    if top_dir not in stats["by_directory"]:
                        stats["by_directory"][top_dir] = {"bytes": 0, "files": 0}
                    stats["by_directory"][top_dir]["bytes"] += size
                    stats["by_directory"][top_dir]["files"] += 1
                except ValueError:
                    pass

        stats["quota"] = {
            "max_bytes": self.quota.max_bytes,
            "max_files": self.quota.max_files,
            "bytes_remaining": self.quota.max_bytes - stats["total_bytes"],
            "files_remaining": self.quota.max_files - stats["total_files"],
        }

        return stats

    # =========================================================================
    # Tenant Data Deletion
    # =========================================================================

    async def delete_all_tenant_data(self) -> Dict[str, Any]:
        """
        Delete ALL storage data for this tenant.

        Used for data sovereignty compliance / account deletion.

        Returns:
            Deletion statistics
        """
        stats = {"local": {"deleted_files": 0, "deleted_bytes": 0}, "minio": {"deleted_objects": 0}}

        # Delete local files
        if self.tenant_path.exists():
            for file_path in self.tenant_path.rglob("*"):
                if file_path.is_file():
                    size = file_path.stat().st_size
                    file_path.unlink()
                    stats["local"]["deleted_files"] += 1
                    stats["local"]["deleted_bytes"] += size

            # Remove directories
            shutil.rmtree(self.tenant_path, ignore_errors=True)

        # Delete MinIO objects
        if MINIO_AVAILABLE and self.minio_client:
            try:
                prefix = f"tenants/{self.tenant.clerk_user_id}/"
                objects = self.minio_client.list_objects(
                    self.minio_bucket,
                    prefix=prefix,
                    recursive=True
                )

                for obj in objects:
                    self.minio_client.remove_object(self.minio_bucket, obj.object_name)
                    stats["minio"]["deleted_objects"] += 1

            except S3Error as e:
                logger.error(f"MinIO deletion error: {e}")

        logger.warning(f"Tenant storage deleted: tenant={self.tenant.clerk_user_id} stats={stats}")

        return stats


async def get_tenant_storage(
    tenant: Optional[TenantContext] = None
) -> TenantStorage:
    """
    Get a TenantStorage instance.

    Args:
        tenant: Optional tenant context (uses current if not provided)

    Returns:
        TenantStorage instance
    """
    if tenant is None:
        tenant = get_current_tenant()

    if tenant is None:
        raise TenantStorageError("No tenant context available")

    # Get MinIO client if available
    minio_client = None
    if MINIO_AVAILABLE:
        minio_endpoint = os.getenv("MINIO_ENDPOINT", "localhost:9000")
        minio_access_key = os.getenv("MINIO_ACCESS_KEY")
        minio_secret_key = os.getenv("MINIO_SECRET_KEY")
        minio_secure = os.getenv("MINIO_SECURE", "false").lower() == "true"

        if minio_access_key and minio_secret_key:
            minio_client = Minio(
                minio_endpoint,
                access_key=minio_access_key,
                secret_key=minio_secret_key,
                secure=minio_secure
            )

    return TenantStorage(
        tenant=tenant,
        minio_client=minio_client
    )
