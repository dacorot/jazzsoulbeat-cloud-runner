set -eu
curl --fail --silent --show-error --location --retry 2 --max-time 90 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-ljspeech-medium.tar.bz2 -o voice.tbz
echo "3dfb4b759d8be032a4903a9538d128b0fda2a06ab1de6cbc2d93a97e2dd83dba  voice.tbz" | sha256sum --check
tar -xjf voice.tbz
/usr/bin/python3 -m pip install --target /tmp/voice-lib --only-binary=:all: sherpa-onnx==1.13.8 numpy==2.4.6
