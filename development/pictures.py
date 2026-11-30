"""Validate uploaded pictures and create browser-safe images and thumbnails."""
from io import BytesIO
import warnings

from django import forms
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError


class ProcessPictureForm(forms.Form):
    picture = forms.FileField(
        label='Зураг сонгох',
        widget=forms.ClearableFileInput(attrs={'accept':'image/jpeg,image/png,image/webp,image/gif',
                                               'data-picture-input':''}),
    )

    def clean_picture(self):
        upload = self.cleaned_data['picture']
        if upload.size > 10 * 1024 * 1024:
            raise forms.ValidationError('Зургийн хэмжээ 10 MB-аас бага байх ёстой.')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(upload) as image:
                    if image.format not in ('JPEG', 'PNG', 'WEBP', 'GIF'):
                        raise ValueError('Unsupported image format')
                    if image.width * image.height > 25_000_000:
                        raise ValueError('Image dimensions too large')
                    image.verify()
                upload.seek(0)
                with Image.open(upload) as image:
                    image.load()
                    normalized = ImageOps.exif_transpose(image).convert('RGBA')
                    full = BytesIO()
                    normalized.save(full, format='PNG')
                    normalized.thumbnail((320, 220), Image.Resampling.LANCZOS)
                    thumbnail = BytesIO()
                    normalized.save(thumbnail, format='PNG')
            self.image_content = ContentFile(full.getvalue(), name='picture.png')
            self.thumbnail_content = ContentFile(thumbnail.getvalue(), name='thumbnail.png')
        except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
                Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise forms.ValidationError('Зөвхөн JPEG, PNG, WebP эсвэл GIF зураг оруулна уу.')
        finally:
            upload.seek(0)
        return upload
