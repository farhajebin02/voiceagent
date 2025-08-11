import os
from google.cloud import speech
import pyaudio
import wave

import traceback


def record_audio(filename="record.wav", duration=7):
    RATE = 16000
    CHUNK = 1024
    FORMAT = pyaudio.paInt16
    CHANNELS = 1
    try:
        audio = pyaudio.PyAudio()
        stream = audio.open(format=FORMAT, channels=CHANNELS,
                            rate=RATE, input=True, frames_per_buffer=CHUNK)
        print(f"🎙️ Speak now (recording for {duration} seconds)...")
        frames = []
        for _ in range(0, int(RATE / CHUNK * duration)):
            data = stream.read(CHUNK, exception_on_overflow=False)
            frames.append(data)
        print("✅ Recording complete.")
        stream.stop_stream()
        stream.close()
        audio.terminate()
        with wave.open(filename, 'wb') as wf:
            wf.setnchannels(CHANNELS)
            wf.setsampwidth(audio.get_sample_size(FORMAT))
            wf.setframerate(RATE)
            wf.writeframes(b''.join(frames))
        return filename
    except Exception as e:
        print(f"❌ Error recording audio: {e}")
        return None
    finally:
        if 'stream' in locals():
            stream.stop_stream()
            stream.close()
        if 'audio' in locals():
            audio.terminate()

def speech_to_text():
    try:
        if not os.getenv("GOOGLE_APPLICATION_CREDENTIALS"):
            raise ValueError("GOOGLE_APPLICATION_CREDENTIALS not set")
        
        client = speech.SpeechClient()
        audio_file = record_audio()
        if not audio_file or not os.path.exists(audio_file):
            print("❌ No audio file recorded.")
            return None
        
        with open(audio_file, "rb") as audio_file:
            content = audio_file.read()
        
        audio = speech.RecognitionAudio(content=content)
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=16000,
            language_code="en-US",
            enable_automatic_punctuation=True
        )
        print("📡 Sending audio to Google Cloud for transcription...")
        response = client.recognize(config=config, audio=audio)
        
        if not response.results:
            print("❌ No transcription results returned.")
            return None
        
        transcription = response.results[0].alternatives[0].transcript.lower()
        print(f"📝 Transcription Result: {transcription}")
        return transcription
    except Exception as e:
        print(f"❌ Error transcribing audio: {e}")
        print("Full traceback:")
        traceback.print_exc()
        return None

if __name__ == "__main__":
    result = speech_to_text()
    print(f"Test result: {result}")