# TIBICEN v0.4.0: catalogue code

The [Zenodo v0.4.0 release](https://zenodo.org/records/23665374) contains the data, provenance and complete reproducibility package. This directory contains the corresponding Python code, tests and notebook; it does not redistribute the Latin texts or images.

Download and extract `TIBICEN_0.4.0_DATASET_ONLY.zip` from Zenodo. From this directory, link its data directory and run:

~~~sh
ln -s /absolute/path/to/TIBICEN_0.4.0/data data
python -m unittest discover -s scripts
python scripts/join_examples.py
~~~

The [worked examples](QUICKSTART.md) trace inflected forms to document, line and character offsets; the 27 active inventory entries preserve ambiguity. For a complete notebook run, work in a copy of the extracted archive, which also supplies its provenance and analysis inputs.

Code: [MIT](LICENSE-CODE). Dataset: [version DOI](https://doi.org/10.5281/zenodo.23665374) · [all versions](https://doi.org/10.5281/zenodo.22761660). Related earlier software: [LatinMusic on HAL](https://hal.science/hal-05644203v1).
