from urllib.parse import quote

from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


def universo_image_upload_path(instance, filename):
    categoria_slug = instance.categoria.slug if instance.categoria_id else 'registros'
    return f'universo/{categoria_slug}/{filename}'


@deconstructible
class PrivateUniverseImageStorage(FileSystemStorage):
    """Private local or Supabase S3 storage served only through guarded views."""

    def __init__(self):
        super().__init__(
            location=settings.PRIVATE_MEDIA_ROOT,
            base_url='/private-files/',
        )
        self._s3 = None
        if settings.USE_SUPABASE_STORAGE:
            import boto3
            from botocore.config import Config

            self._bucket_name = settings.SUPABASE_STORAGE_ENV['bucket_name']
            self._s3 = boto3.client(
                's3',
                endpoint_url=settings.SUPABASE_STORAGE_ENV['endpoint_url'],
                region_name=settings.SUPABASE_STORAGE_ENV['region_name'],
                aws_access_key_id=settings.SUPABASE_STORAGE_ENV['access_key'],
                aws_secret_access_key=settings.SUPABASE_STORAGE_ENV['secret_key'],
                config=Config(
                    signature_version='s3v4',
                    s3={'addressing_style': 'path'},
                ),
            )

    def _open(self, name, mode='rb'):
        if self._s3 is None:
            return super()._open(name, mode)
        objeto = self._s3.get_object(Bucket=self._bucket_name, Key=name)
        return File(objeto['Body'], name=name)

    def _save(self, name, content):
        if self._s3 is None:
            return super()._save(name, content)
        name = self.get_available_name(name)
        self._s3.upload_fileobj(content, self._bucket_name, name)
        return name

    def exists(self, name):
        if self._s3 is None:
            return super().exists(name)
        from botocore.exceptions import ClientError

        try:
            self._s3.head_object(Bucket=self._bucket_name, Key=name)
        except ClientError as error:
            if error.response.get('Error', {}).get('Code') in {
                '404', 'NoSuchKey', 'NotFound',
            }:
                return False
            raise
        return True

    def delete(self, name):
        if self._s3 is None:
            return super().delete(name)
        self._s3.delete_object(Bucket=self._bucket_name, Key=name)

    def size(self, name):
        if self._s3 is None:
            return super().size(name)
        return self._s3.head_object(Bucket=self._bucket_name, Key=name)['ContentLength']

    def get_modified_time(self, name):
        if self._s3 is None:
            return super().get_modified_time(name)
        return self._s3.head_object(Bucket=self._bucket_name, Key=name)['LastModified']

    def url(self, name):
        # Never expose an S3 object URL; all reads pass through guarded views.
        return f'/private-files/{quote(name, safe="/")}'
