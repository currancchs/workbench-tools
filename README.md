# Workbench tools

Three small tools to go with my December project notes. They work locally. The Python examples need Python 3.10 or newer and use the standard library.

## Building a review copy

The part of my file publisher I wanted to share is the check **before** a release replaces anything. `release_builder.py` takes a closed set of already reviewed folders and writes a new tar file with a content manifest. It stops if a required folder is missing, an unexpected folder is present, a file changes during the build or two paths would collide after normalization.

Try this in a new scratch directory alongside the script.

```sh
python -c "from pathlib import Path; p=Path('stage/Example'); p.mkdir(parents=True); (p/'note.txt').write_text('Example')"
python release_builder.py stage review Example
```

Open the resulting archive locally. The manifest lists the approved directory, relative paths, sizes and SHA-256 file digests. Running the same command again with identical input leaves the earlier archive intact and reports that it exists.

Use a frozen, trusted, local staging tree. The tool will include the contents of every accepted file inside the approved directories. It cannot decide which documents are appropriate to release or remove personal information from them. Keep the output separate and private. This example omits the production transport, signing, identity management, access rules and deployment. It never connects to a file server or publishes anything.

## Comparing two routes

```sh
python paired_timings.py sample.csv
```

The example has 13 pairs of timings for the same static file. Only the pair number, side and elapsed milliseconds remain. The summary shows the median for each side and the pair with the biggest difference. In the first pair, most of the extra time went by before the response headers arrived.

For your own measurements use a CSV with the same four columns. Use one A and one B row for each pair. Measure from the start of the request on an established connection to the response headers, then from the headers to the last byte. Check that both sides returned the same content before comparing times. The script works offline and makes no requests.

## Watching GDI objects

[Watch a local process during a repeatable test](GDI.md). This is a standalone companion to the PaperPort write-up.

## Checks

Run `python -B -m unittest -v test_workbench` in this directory. The tests use disposable sample documents and local timing data.
