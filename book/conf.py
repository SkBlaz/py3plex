#!/usr/bin/env python3
#
# Practical Multilayer Network Analysis with Py3plex - Book Configuration
#

import os
import sys
import subprocess
from pathlib import Path

from docutils import nodes

# Add py3plex to path
sys.path.insert(0, os.path.abspath('../py3plex'))

# -- Project information -----------------------------------------------------

project = 'Practical Multilayer Network Analysis with Py3plex'
copyright = '2026, Blaž Škrlj'
author = 'Blaž Škrlj'
today = '2026'

# The version info for the project
version = '2.0.96'
release = '2.0.96'

# -- General configuration ---------------------------------------------------

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.napoleon',
    'sphinx.ext.mathjax',
    'sphinx.ext.viewcode',
    'sphinx.ext.intersphinx',
]

templates_path = ['_templates']

source_suffix = '.rst'

master_doc = 'index'

language = 'en'

exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']

pygments_style = 'sphinx'

# -- Options for HTML output -------------------------------------------------

html_theme = 'sphinx_rtd_theme'

html_theme_options = {
    'navigation_depth': 4,
    'logo_only': False,
    'display_version': True,
    'prev_next_buttons_location': 'both',
    'style_external_links': False,
    'collapse_navigation': False,
    'sticky_navigation': True,
}

html_title = 'Practical Multilayer Network Analysis with Py3plex'

# Add custom static files
html_static_path = ['_static']

# Add custom CSS files
html_css_files = [
    'custom.css',
]

# -- Options for LaTeX/PDF output --------------------------------------------

latex_engine = 'pdflatex'
latex_docclass = {'manual': 'book'}

latex_elements = {
    'papersize': 'letterpaper',
    'pointsize': '10pt',
    'preamble': r"""
        \usepackage{amsmath}
        \usepackage{amssymb}
        % Disable hyphenation in verbatim/code blocks to prevent soft-hyphen artifacts
        \usepackage{fancyvrb}
        \usepackage{needspace}
        \usepackage{etoolbox}
        % Digital edition: do not insert empty verso pages.
        \let\cleardoublepage\clearpage
        % Keep the RST bibliography title without a second chapter.
        \patchcmd{\thebibliography}{\chapter*{\bibname}}{}{}{
            \PackageError{py3plex-book}{Duplicate bibliography patch failed}{
                The book requires the book document class.}
        }
        \renewenvironment{sphinxthebibliography}[1]
            {\begin{thebibliography}{#1}}{\end{thebibliography}}
        % Ensure proper UTF-8 handling to prevent ￾ artifacts
        \DeclareUnicodeCharacter{FFFE}{}
    """,
    'figure_align': 'htbp',
    'tableofcontents': r"""
        \begingroup
        \makeatletter
        \renewcommand{\l@chapter}[2]{\@dottedtocline{0}{0pt}{2em}{#1}{#2}}
        \makeatother
        \tableofcontents
        \endgroup
    """,
    # Set proper table of contents depth for PDF
    'extraclassoptions': 'openany,oneside',
    # Prevent "(continues on next page)" markers and wrap indicators in code blocks and tables
    # verbatimhintsturnover=false: removes "(continues on next page)"
    # verbatimwrapslines=false: disables line wrapping (prevents ˓→ markers)
    # verbatimvisiblespace=false: prevents ␣ visible-space markers
    'sphinxsetup': 'verbatimhintsturnover=false, verbatimwrapslines=false, verbatimvisiblespace=false',
}

latex_documents = [
    (
        master_doc,
        'py3plex_book.tex',
        'Practical Multilayer Network Analysis with Py3plex',
        'Blaž Škrlj',
        'manual',
    ),
]

# Use chapter-level sectioning for PDF (makes ToC show chapters properly)
latex_toplevel_sectioning = 'chapter'

# Set ToC depth for better PDF navigation
latex_domain_indices = True
latex_show_pagerefs = True
latex_show_urls = 'footnote'

# -- Options for manual page output ------------------------------------------

man_pages = [
    (
        master_doc,
        'py3plex_book',
        'Practical Multilayer Network Analysis with Py3plex',
        [author],
        1,
    )
]

# -- Options for Epub output -------------------------------------------------

epub_title = project
epub_exclude_files = ['search.html']

# -- Extension configuration -------------------------------------------------

# Napoleon settings
napoleon_google_docstring = True
napoleon_numpy_docstring = True
napoleon_include_init_with_doc = False
napoleon_include_private_with_doc = False
napoleon_include_special_with_doc = True
napoleon_use_admonition_for_examples = False
napoleon_use_admonition_for_notes = False
napoleon_use_admonition_for_references = False
napoleon_use_ivar = False
napoleon_use_param = True
napoleon_use_rtype = True

# Intersphinx configuration
intersphinx_mapping = {
    'python': ('https://docs.python.org/3', None),
    'numpy': ('https://numpy.org/doc/stable/', None),
    'networkx': ('https://networkx.org/documentation/stable/', None),
}

# Math support
mathjax_path = 'https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-mml-chtml.js'


def generate_companion(app):
    """Regenerate claim-bearing evidence before Sphinx reads source files."""
    root = Path(__file__).resolve().parents[1]
    subprocess.run(
        [sys.executable, str(root / 'scripts/book_companion.py')],
        cwd=root,
        check=True,
    )


def keep_short_listings(app, doctree, docname):
    """Keep short listings complete without preventing long source pagination."""
    if app.builder.format != 'latex':
        return
    for block in list(doctree.findall(nodes.literal_block)):
        lines = len(block.astext().splitlines())
        if lines <= 20:
            space = nodes.raw(
                '', rf'\Needspace{{{lines + 3}\baselineskip}}', format='latex'
            )
            block.parent.insert(block.parent.index(block), space)


def setup(app):
    app.connect('builder-inited', generate_companion)
    app.connect('doctree-resolved', keep_short_listings)
    return {'parallel_read_safe': True, 'parallel_write_safe': True}
