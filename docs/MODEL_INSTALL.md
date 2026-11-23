# Installing the hand model (once, on purpose)

The maintained MediaPipe API needs a model file named **`hand_landmarker.task`**. It is **not** part
of the MediaPipe package and HandMouse **never downloads it**. You install it once, yourself.
(The old API, used by an already working environment with `mediapipe==0.10.14`, has the model inside
the package and keeps working until you move on.)

## Steps

1. On a computer with internet, download the "hand_landmarker" model from the official MediaPipe
   documentation page for Hand Landmarker (Google AI Edge, "Models" section). At the time of writing
   the "float16" model is served from
   `https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task`.
   Check the address on the official page before using it: it could have changed.
2. Put the file in the project's `models` folder: `models\hand_landmarker.task`.
3. Compute its SHA-256 and write it next to the model:
   ```powershell
   certutil -hashfile models\hand_landmarker.task SHA256
   ```
   Copy the long hexadecimal line into a new text file `models\hand_landmarker.task.sha256`
   (just the hex string). Compare it with the checksum published by the official source if one is
   given. From then on, HandMouse refuses a model that does not match this file.
4. Build or run as usual. The Windows build script bundles both files into the .exe.

The program looks for the model in this order: `--model PATH` or the `HANDMOUSE_MODEL` setting,
the folder unpacked from the .exe, a `models` folder next to the .exe, the project's `models`
folder, and the `models` folder of the current directory.

**NOT VERIFIED here:** the official checksum was not available offline, so no expected value is
recorded in this repository. Record your own after downloading.
