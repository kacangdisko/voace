"""Download the speech models into models/: Nemotron + Silero VAD (sherpa-onnx GitHub releases) and,
with --whisper, Whisper small for Bahasa campur mode (Hugging Face). Models already there are skipped.

    python scripts/download_models.py --whisper    # what the installers run
    python scripts/download_models.py --chunk 160 1120   # extra Nemotron variants for experiment E6

Use a variant with: COACH_ASR_MODEL=models/nemotron-en-160ms
"""
import argparse
import tarfile
import urllib.request
from pathlib import Path

MODELS = Path(__file__).resolve().parent.parent / "models"
BASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
NEMOTRON = "sherpa-onnx-nemotron-speech-streaming-en-0.6b-{ms}ms-int8-2026-04-25"
CHUNKS = [80, 160, 560, 1120]


def fetch(url: str, dest: Path) -> None:
    def progress(blocks, block_size, total):
        print(f"\r  {dest.name}: {min(blocks * block_size, total) / 1e6:.0f}/{total / 1e6:.0f} MB", end="")
    urllib.request.urlretrieve(url, dest, progress)
    print()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunk", type=int, nargs="+", default=[560], choices=CHUNKS)
    ap.add_argument("--whisper", action="store_true", help="also Whisper small (464 MB) for Bahasa mode")
    args = ap.parse_args()
    chunks = args.chunk
    MODELS.mkdir(exist_ok=True)

    vad = MODELS / "silero_vad.onnx"
    if not vad.exists():
        fetch(BASE + "silero_vad.onnx", vad)

    for ms in chunks:
        target = MODELS / f"nemotron-en-{ms}ms"
        if target.exists():
            print(f"  {target.name}: already there")
            continue
        name = NEMOTRON.format(ms=ms)
        archive = MODELS / f"{name}.tar.bz2"
        fetch(f"{BASE}{name}.tar.bz2", archive)
        with tarfile.open(archive) as tar:
            tar.extractall(MODELS, filter="data")
        (MODELS / name).rename(target)
        archive.unlink()

    whisper = MODELS / "faster-whisper-small"
    if args.whisper and not (whisper / "model.bin").exists():
        from huggingface_hub import snapshot_download
        print(f"  {whisper.name}: downloading from Hugging Face (464 MB)")
        snapshot_download("Systran/faster-whisper-small", local_dir=whisper)
    print(f"Models ready in {MODELS}")


if __name__ == "__main__":
    main()
