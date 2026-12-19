"""Extract the offline Windows OCR runtime from fixed npm archives without running package scripts."""
import base64, hashlib, io, tarfile
from pathlib import Path
from urllib.request import urlopen

out = Path(__file__).resolve().parents[1] / 'ocr'
out.mkdir(exist_ok=True)
core = 'tesseract.js-core-6.1.2.tgz'
packages = {
    core: ('pv4GjmramjdObhDyR1q85Td8X60Puu/lGQn7Kw2id05LLgHhAcWgnz6xSdMCSxBMWjQDmMyDXPTC2aqADdpiow==',
           {'tesseract-core-lstm.wasm.js': 'engine.js', 'LICENSE': 'LICENSE'}),
}
for lang, digest in [
    ('chi_sim', 'iuErURkPbECDUazgsLn/r3c+tU2y5o5S/w14d0A/YiagfsjYyZKgTo75RUpsGJ311qtu0dIX4hqnXAAjmqf2CA=='),
    ('eng', 'mbTumm6KQPUHyzTPQaF3ObXYnx0SqqfV2nabqFVQBwD6Kl7PhGSLSzOlfFTWy0P3BjghaSKA2W9GB19Jk+ZcTg=='),
]:
    name = lang + '.traineddata.gz'
    packages[f'tesseract.js-data-{lang}-1.0.0.tgz'] = (digest, {'4.0.0_best_int/' + name: name})


def prepare(cache=None):
    for filename, (digest, members) in packages.items():
        if cache:
            data = (Path(cache) / filename).read_bytes()
        else:
            slug = filename.removeprefix('tesseract.js-data-')
            mod = 'tesseract.js-core' if filename == core else '@tesseract.js-data/' + slug.split('-')[0]
            with urlopen(f'https://registry.npmjs.org/{mod}/-/{slug}', timeout=240) as response:
                data = response.read()
        if hashlib.sha512(data).digest() != base64.b64decode(digest):
            raise SystemExit(f'OCR integrity mismatch: {filename}')
        with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tgz:
            for member, name in members.items():
                target = out / name
                item = tgz.getmember('package/' + member)
                if not item.isfile() or target.is_symlink() or out.is_symlink():
                    raise SystemExit('Invalid OCR entry: ' + member)
                content = tgz.extractfile(item).read()
                if target.exists() and target.read_bytes() != content:
                    raise SystemExit(f'Local change protected: {target}')
                target.write_bytes(content)
