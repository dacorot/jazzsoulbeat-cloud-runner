set -eu
curl --fail --silent --show-error --location --retry 2 --max-time 180 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-en-v0_19.tar.bz2 -o voice.tbz
echo "912804855a04745fa77a30be545b3f9a5d15c4d66db00b88cbcd4921df605ac7  voice.tbz" | sha256sum --check
tar -xjf voice.tbz
/usr/bin/python3 -m pip install --target /tmp/voice-lib --only-binary=:all: sherpa-onnx==1.13.8 numpy==2.4.6
