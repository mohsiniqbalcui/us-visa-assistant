# Reading scans and photos

`eng.traineddata` is the fast English model of the Tesseract project, from https://github.com/tesseract-ocr/tessdata_fast.
Its license is Apache 2.0, see `LICENSE`. The reader itself is part of PyMuPDF, so no other program has to be installed.
For another language, add its file from the same page and its code to `LANGUAGES` in `app/services/scan_reader.py`.
