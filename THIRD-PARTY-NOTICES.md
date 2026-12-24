# Avisos de terceiros

Dependências de produção do YouChannel e suas licenças, lidas dos metadados dos pacotes. Cada componente continua sob a licença do seu autor.

Os textos integrais de licença vão no instalador, na pasta `resources/licenses`, gerada no build por `scripts/collect-licenses.py`.

## Componentes que pedem atenção

| Componente | Licença | Observação |
|---|---|---|
| FFmpeg (`win64-gpl`, build `N-129999-g28c10b376f`) | GPL | Vai no instalador com sua licença; código-fonte indicado no [README](README.md) |
| `av` (usado pelo faster-whisper) | BSD-3-Clause no pacote | O pacote para Windows leva libx264 e libx265 (GPL) no processo do motor; código-fonte pelo projeto [PyAV](https://github.com/PyAV-Org/PyAV) |
| PyInstaller (bootloader do motor) | GPL-2.0 com exceção para o programa empacotado | Ferramenta de build |
| `certifi`, `tqdm` | MPL-2.0 (ou combinada) | Copyleft por arquivo |
| Modelo BlazeFace (`blaze_face_short_range.tflite`) | Apache-2.0, conforme o [model card oficial](https://storage.googleapis.com/mediapipe-assets/MediaPipe%20BlazeFace%20Model%20Card%20(Short%20Range).pdf) | Vai no motor |
| Modelos do faster-whisper | Baixados pelo usuário | Não vão no instalador |

## App (Electron)

| Pacote | Versão | Licença |
|---|---|---|
| `argparse` | 2.0.1 | Python-2.0 |
| `builder-util-runtime` | 9.7.0 | MIT |
| `debug` | 4.4.3 | MIT |
| `electron` | 45.7.0 | MIT |
| `electron-updater` | 6.8.11 | MIT |
| `fs-extra` | 10.1.0 | MIT |
| `graceful-fs` | 4.2.12 | BlueOak-1.0.0 |
| `js-yaml` | 4.3.3 | MIT |
| `jsonfile` | 6.2.1 | MIT |
| `lazy-val` | 1.0.5 | MIT |
| `lodash.escaperegexp` | 4.1.2 | MIT |
| `lodash.isequal` | 4.5.0 | MIT |
| `ms` | 2.1.3 | MIT |
| `openapi-fetch` | 0.17.0 | MIT |
| `openapi-typescript-helpers` | 0.1.0 | MIT |
| `react` | 19.3.1 | MIT |
| `react-dom` | 19.3.1 | MIT |
| `sax` | 1.6.1 | BlueOak-1.0.0 |
| `scheduler` | 0.28.0 | MIT |
| `semver` | 7.8.6 | ISC |
| `supports-color` | 10.2.2 | MIT |
| `tailwindcss` | 4.3.5 | MIT |
| `tiny-typed-emitter` | 2.1.0 | MIT |
| `universalify` | 2.0.1 | MIT |

O Electron inclui o Chromium e o Node.js; o instalador traz o arquivo `LICENSES.chromium.html` do próprio Electron (não verificado: o instalador só é gerado no CI Windows).

## Motor (Python)

O motor leva também o interpretador Python (licença PSF).

| Pacote | Versão | Licença |
|---|---|---|
| `absl-py` | 2.5.1 | Apache-2.0 |
| `alembic` | 1.20.1 | MIT |
| `annotated-doc` | 0.0.7 | MIT |
| `annotated-types` | 0.8.0 | MIT |
| `anyio` | 4.16.0 | MIT |
| `av` | 18.1.1 | BSD-3-Clause |
| `certifi` | 2026.11.20 | Mozilla Public License 2.0 (MPL 2.0) |
| `cffi` | 2.1.1 | MIT-0 |
| `click` | 8.5.1 | BSD-3-Clause |
| `colorama` | 0.4.6 | BSD (classificador do PyPI) |
| `contourpy` | 1.4.0 | BSD-3-Clause |
| `ctranslate2` | 4.9.3 | MIT |
| `cycler` | 0.12.1 | BSD License |
| `fastapi` | 0.168.1 | MIT |
| `faster-whisper` | 1.2.1 | MIT License |
| `filelock` | 4.6.1 | MIT |
| `flatbuffers` | 25.12.19 | Apache Software License |
| `fonttools` | 4.69.1 | MIT |
| `fsspec` | 2026.9.0 | BSD-3-Clause |
| `h11` | 0.16.0 | MIT License |
| `hf-xet` | 1.8.2 | Apache-2.0 |
| `httpcore2` | 2.18.1 | BSD-3-Clause |
| `httpx2` | 2.18.1 | BSD-3-Clause |
| `huggingface-hub` | 2.7.0 | Apache Software License |
| `idna` | 3.22 | BSD-3-Clause |
| `kiwisolver` | 1.5.1 | BSD License |
| `mako` | 1.4.3 | MIT |
| `markupsafe` | 3.0.4 | BSD-3-Clause |
| `matplotlib` | 3.11.2 | Python Software Foundation License |
| `mediapipe` | 1.4.0 | Apache Software License |
| `numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| `onnxruntime` | 1.32.0 | MIT License |
| `opencv-contrib-python` | 5.1.0.95 | Apache Software License |
| `opentelemetry-api` | 1.46.1 | Apache-2.0 |
| `packaging` | 26.4 | Apache-2.0 OR BSD-2-Clause |
| `pillow` | 13.0.0 | MIT-CMU |
| `protobuf` | 7.37.0 | BSD-3-Clause |
| `pycparser` | 3.12 | BSD-3-Clause |
| `pydantic` | 2.14.4 | MIT |
| `pydantic-core` | 2.50.5 | MIT |
| `pyparsing` | 3.3.4 | MIT |
| `python-dateutil` | 4.0.0 | BSD-3-Clause |
| `pyyaml` | 6.0.5 | MIT License |
| `send2trash` | 2.2.0 | BSD-3-Clause |
| `sounddevice` | 0.5.6 | MIT |
| `sqlalchemy` | 2.1.10 | MIT |
| `starlette` | 1.10.0 | BSD-3-Clause |
| `tokenizers` | 0.23.3 | Apache Software License |
| `tqdm` | 4.70.2 | MPL-2.0 AND MIT |
| `truststore` | 0.10.5 | MIT |
| `typing-extensions` | 4.16.0 | PSF-2.0 |
| `typing-inspection` | 0.4.5 | MIT |
| `tzdata` | 2026.6 | Apache-2.0 |
| `uvicorn` | 0.57.0 | BSD-3-Clause |
