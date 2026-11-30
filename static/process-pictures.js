document.querySelectorAll('[data-picture-upload]').forEach((form) => {
  const input = form.querySelector('[data-picture-input]');
  const preview = form.querySelector('[data-picture-preview]');
  let objectUrl;
  input.addEventListener('change', () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    preview.hidden = true;
    preview.removeAttribute('src');
    input.setCustomValidity('');
    const file = input.files[0];
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp', 'image/gif'].includes(file.type)) {
      input.setCustomValidity('Зөвхөн JPEG, PNG, WebP эсвэл GIF зураг сонгоно уу.');
    } else if (file.size > 10 * 1024 * 1024) {
      input.setCustomValidity('Зургийн хэмжээ 10 MB-аас бага байх ёстой.');
    } else {
      objectUrl = URL.createObjectURL(file);
      preview.src = objectUrl;
      preview.hidden = false;
    }
    if (!input.checkValidity()) input.reportValidity();
  });
  preview.addEventListener('error', () => {
    preview.hidden = true;
    input.setCustomValidity('Зөв зургийн файл сонгоно уу.');
  });
});
