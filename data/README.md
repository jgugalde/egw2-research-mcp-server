# data/

Put the White Estate's EPUB books here, named as egwwritings.org names them:
`en_` + the book's code + `.epub`, for example `en_AH.epub` (*The Adventist
Home*) or `en_RH.epub` (*The Review and Herald*). The Adventist Pioneer EPUBs
you make with `apl2epub.py` and `aplsite2epub.py` go here too, as `apl_` + code
+ `.epub` (`apl_ARSH.epub`, `apl_LOM.epub` …), and so do the Letters and Manuscripts
volumes `ltms2epub.py` makes (`en_1LtMs.epub` … `en_25LtMs.epub`, with the
site's packages they come from in `ltms_json/`).

Everything in this folder except this README is git-ignored. The books are
© Ellen G. White Estate, Inc. and their publishers, licensed for your personal
use only, and must not be committed.

## Which files

`works.json` in the project folder lists every file the index expects (1,167
entries: 655 White Estate EPUBs to download, the 25 Letters and Manuscripts
volumes and 79 other titles made from the site's text, and 408 Pioneer works), with its code, title,
library and collection. A file that is not
listed there is not indexed; add an entry for it to include it.

## Downloading

1. Find the book in the White Estate's full collection at
   [egwwritings.org/allCollection/en](https://egwwritings.org/allCollection/en),
   or open it on [egwwritings.org](https://egwwritings.org).
2. Choose the **EPUB** download. Keep the file name it is given
   (`en_CODE.epub`).
3. Save it in this folder.

A duplicate download named like `en_CODE (1).epub` can be deleted.

Two books sit outside the EGW Writings collection or under another name:

- **Ellen G. White Comments, SDA Bible Commentary** (`en_1BC.epub` … `en_7BC.epub`,
  `en_7ABC.epub`) are in the **Bible › Commentaries** collection.
- **Christian Service** is listed as `1ChS`, but its download link fails; the file
  is served under its old name, `en_ChS.epub`
  ([direct link](https://media2.egwwritings.org/epub/en_ChS.epub)).

## Letters and Manuscripts

The White Estate's 25 bound volumes of Ellen White's letters and manuscripts
(*Letters and Manuscripts — Volume 1 (1844 - 1868)* … *Volume 25 (1910 - 1915)*,
in EGW Writings › Letters & Manuscripts › Bound Volumes) can be read on
egwwritings.org but have no EPUB. Their reader downloads each volume as a
package of the site's own text and references, and `ltms2epub.py` turns the 25
packages into EPUBs:

```
python ltms2epub.py --download
```

`--download` fetches the packages into `ltms_json/` (about 50 MB) and checks
each against the hash the site gives for it; without it the packages already
there are used. It then writes `en_1LtMs.epub` … `en_25LtMs.epub` (36 MB) in
about 15 seconds. Each numbered paragraph keeps the site's reference
(`{7LtMs, Lt 70, 1891, par. 1}`); the addressee, place, date and "Copied from"
lines stay in the text, as on the site, and the site's notes become footnotes.
`python tests/check_ltms.py` checks the EPUBs against the packages. The text is
© Ellen G. White Estate, Inc., for your personal use like the other books.

## Other titles without an EPUB

The same goes for 79 more titles of the site's **EGW Writings** and
**Reference** collections, from *Principles for Christian Leaders* and *The
Conflict* series to *Counsels for Youth*, *My Journey to Life*, research
documents, the Topical Index and Josephus. `site2epub.py` lists them from the
site's catalogue, fetches their packages into `site_json/` (about 54 MB) and
writes `en_CODE.epub`:

```
python site2epub.py --catalogue --download
```

`--catalogue` reads the list again from the site (`site_json/catalogue.json`
holds it); without it the saved list is used. Titles the site sells or keeps
for signed-in users are left out. `python tests/check_site.py` checks the EPUBs
against the packages.

## The Adventist Pioneers

Almost none of the Words of the Adventist Pioneers are on egwwritings.org as
EPUBs (2 of its 676 Pioneer titles). `apl2epub.py` writes them from the index of
[egw-research-mcp-server](https://github.com/jgugalde/egw-research-mcp-server),
which you build from your own EGW Research 2008 CD-ROM:

```
python apl2epub.py ../egw-research-mcp-server/egw.sqlite
```

It writes 399 files (about 100 MB) in about 15 seconds. Each paragraph carries
the CD-ROM's own reference, date, author and headings, so the index cites the
Pioneers as the CD-ROM does (`{1846 ORLC, LOM 36.1}`).

The site's Adventist Pioneer Library has the same books and pamphlets in a
newer, edited form (typographic quotes and dashes, Bible books spelled out,
footnotes as notes, small corrections) on the same pages, and nine titles the
CD-ROM lacks. Its reader downloads each title as a package of the site's text,
and `aplsite2epub.py` rebuilds the CD-ROM's books and pamphlets from them,
keeping the CD-ROM's references, and adds the nine:

```
python aplsite2epub.py --catalogue --download
```

`--catalogue` reads the site's list of the library again (`apl_json/catalogue.json`
holds it); `--download` fetches the packages into `apl_json/` (about 57 MB),
each checked against the site's hash. It writes 364 EPUBs in about two minutes
and moves the CD-ROM EPUBs they replace to `apl_cdrom/` (31 MB). Each reference
takes its year and author from the CD-ROM paragraph with the same page and
paragraph (`{1865 JNA, CRBJ 5.2}`); paragraphs of the CD-ROM edition the site
lacks (book indexes, the CD-ROM's author biographies) are kept. The periodicals
and five other titles stay the CD-ROM's (see the top of the script). Run it
again after `apl2epub.py`. `python tests/check_aplsite.py` checks the EPUBs
against the packages and the CD-ROM edition.

The files open in any EPUB reader too. They are © the Adventist Pioneer Library
in form and format and, like the CD-ROM, for your personal use.

## Empty EPUBs

A few EPUBs on egwwritings.org contain only a cover and a table of contents.
`build_index.py` skips them and says so. Download the book's **PDF** instead,
put it here as `en_CODE.pdf`, and rebuild the EPUB from it:

```
python pdf2epub.py --reference ../egw-research-mcp-server/egw.sqlite data/en_CODE.pdf
```

This needs `pdftotext` from [Poppler](https://poppler.freedesktop.org/) on the
PATH. `--reference` is optional: it lets the CD-ROM index settle page turns
the PDF leaves unclear. Then clear the file's `skip` in `works.json` and
rebuild the index.

The five pamphlets rebuilt this way are PH045, PH083, PH088, PH141 and PH153.
`IC` and `LTJML` are empty and have no PDF.

## Webster's 1828, A to Z

The White Estate's EPUB of Webster's 1828 (`en_NWAD.epub`) ends at
EXISTENCE. The CD-ROM has the whole dictionary, and the egw-research index
holds it. Copy it here with

```
python webster_from_cdrom.py ../egw-research-mcp-server/egw.sqlite
```

It writes `webster1828.jsonl.gz` (70,568 entries, about 5 MB) in a few
seconds. `build_index.py` then loads it in place of the EPUB, and
`egw2_define` covers A to Z.
