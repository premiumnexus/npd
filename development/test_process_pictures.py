from io import BytesIO
import tempfile

from PIL import Image
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Food, GateApproval, ProcessPicture
from .pictures import ProcessPictureForm
from .workflow import APPROVAL_ROLES


def image_upload(format='PNG', size=(900, 600)):
    buffer = BytesIO()
    Image.new('RGB', size, color='#c28844').save(buffer, format=format)
    return SimpleUploadedFile('product.'+format.lower(), buffer.getvalue(), content_type='image/'+format.lower())


class ProcessPicturesTests(TestCase):
    def setUp(self):
        media = tempfile.TemporaryDirectory()
        self.addCleanup(media.cleanup)
        override = self.settings(MEDIA_ROOT=media.name)
        override.enable()
        self.addCleanup(override.disable)
        self.user = User.objects.create_user('picture-editor')
        self.food = Food.objects.create(name='Picture process', owner=self.user)
        self.url = reverse('detail', args=[self.food.pk])
        self.client.force_login(self.user)

    def upload(self, **kwargs):
        return self.client.post(self.url, {'action':'picture_upload','picture':image_upload(), **kwargs})

    def test_gallery_replaces_duplicate_panel_and_persists_multiple_images(self):
        for _ in range(2):
            self.assertEqual(self.upload().status_code, 302)
        response = self.client.get(self.url)
        self.assertContains(response, 'Бүтээгдэхүүний зураг')
        self.assertNotContains(response, 'Хариуцах баг ба шийдвэрийн дараалал')
        self.assertContains(response, '?thumbnail=1', count=2)
        self.assertEqual(self.food.pictures.count(), 2)
        self.assertTrue(all(picture.uploader == self.user for picture in self.food.pictures.all()))
        self.food.stage = 'gate1'
        self.food.save()
        self.assertContains(self.client.get(self.url), '?thumbnail=1', count=2)

    def test_image_responses_are_private_and_thumbnail_is_small(self):
        self.upload()
        picture = self.food.pictures.get()
        url = reverse('process_picture', args=[picture.pk])
        response = self.client.get(url+'?thumbnail=1')
        self.assertEqual(response['Content-Type'], 'image/png')
        self.assertEqual(response['Cache-Control'], 'private, no-store')
        thumbnail = Image.open(BytesIO(b''.join(response.streaming_content)))
        self.assertEqual(thumbnail.size, (320, 213))
        response = self.client.get(url)
        image = Image.open(BytesIO(b''.join(response.streaming_content)))
        self.assertEqual(image.size, (900, 600))
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.assertEqual(self.client.get(url+'?thumbnail=1').status_code, 302)
        self.assertEqual(self.upload().status_code, 302)
        self.assertEqual(ProcessPicture.objects.count(), 1)

    def test_rejects_non_images_spoofed_types_corrupt_images_and_unsupported_formats(self):
        bad_uploads = [
            SimpleUploadedFile('document.pdf', b'%PDF-1.4 invalid', content_type='application/pdf'),
            SimpleUploadedFile('fake.png', b'not a picture', content_type='image/png'),
            SimpleUploadedFile('fake.svg', b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', content_type='image/svg+xml'),
            image_upload('BMP'),
            SimpleUploadedFile('truncated.png', image_upload().read()[:40], content_type='image/png'),
        ]
        for uploaded in bad_uploads:
            with self.subTest(name=uploaded.name):
                response = self.upload(picture=uploaded)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context['picture_form'].errors)
        self.assertFalse(ProcessPicture.objects.exists())

    def test_all_advertised_formats_are_accepted(self):
        for format in ('JPEG', 'PNG', 'WEBP', 'GIF'):
            with self.subTest(format=format):
                form = ProcessPictureForm(files={'picture':image_upload(format)})
                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(Image.open(form.thumbnail_content).format, 'PNG')

    def test_rejects_oversized_files_and_missing_image(self):
        uploaded = SimpleUploadedFile('big.png', b'x'*(10*1024*1024+1), content_type='image/png')
        response = self.upload(picture=uploaded)
        self.assertTrue(response.context['picture_form'].errors)
        response = self.client.post(self.url, {'action':'picture_upload'})
        self.assertTrue(response.context['picture_form'].errors)
        self.assertFalse(ProcessPicture.objects.exists())

    def test_picture_changes_clear_approvals_but_invalid_upload_does_not(self):
        self.food.review_status = 'manager'
        self.food.save()
        GateApproval.objects.create(food=self.food, stage='gate0', role=APPROVAL_ROLES[0], actor=self.user)
        self.upload(picture=SimpleUploadedFile('bad.png', b'invalid', content_type='image/png'))
        self.assertTrue(self.food.gate_approvals.exists())
        self.assertEqual(self.upload().status_code, 302)
        self.assertFalse(self.food.gate_approvals.exists())
        GateApproval.objects.create(food=self.food, stage='gate0', role=APPROVAL_ROLES[0], actor=self.user)
        picture = self.food.pictures.get()
        response = self.client.post(self.url, {'action':'picture_remove','picture_id':picture.pk})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(self.food.gate_approvals.exists())
        self.assertFalse(self.food.pictures.exists())

    def test_cannot_delete_other_process_image_or_modify_readonly_process(self):
        self.upload()
        picture = self.food.pictures.get()
        other = Food.objects.create(name='Other process', owner=self.user)
        response = self.client.post(reverse('detail', args=[other.pk]), {'action':'picture_remove','picture_id':picture.pk})
        self.assertEqual(response.status_code, 404)
        self.food.completed = True
        self.food.save()
        self.assertEqual(self.upload().status_code, 403)
        self.assertEqual(self.client.post(self.url, {'action':'picture_remove','picture_id':picture.pk}).status_code, 403)
        self.assertEqual(self.food.pictures.count(), 1)
