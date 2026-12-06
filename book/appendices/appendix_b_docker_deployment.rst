Container Identity and Build Inputs
===================================

A tag named ``py3plex:2.0.94`` does not choose source version 2.0.94 and does
not freeze dependencies. Building whatever is in the current directory
under that tag is not an immutable reproduction path.

This book's validated reproduction path is the source archive, Python lock
and recorded CI environment, not a published immutable container. We do
**not** claim a container digest for an image we have not built and archived.

If a study packages this companion in a container, first check out the exact
``source_commit`` recorded by its manifest and install
``book/requirements.lock`` with hash checking.
Record the Dockerfile hash, source archive hash, platform, dependency lock
hash and the **base image digest**. After building, record the actual image
ID, not just its human-readable tag:

.. code-block:: bash

   docker build --iidfile image-id.txt -t py3plex:2.0.94 .
   docker image inspect py3plex:2.0.94 \
       --format '{{.Id}} {{json .RepoDigests}}'
   docker save -o companion-image.tar py3plex:2.0.94
   sha256sum companion-image.tar

These are identity-recording instructions, not the tested book build.
An empty ``RepoDigests`` for an unpushed image is normal; its saved image
and content hash must be archived if others are to use it.
Bind-mounted inputs and the analysis script remain separate build/run inputs.

Keep GUI use local or within a controlled network. The experimental GUI
is not the source of this edition's generated results; see :ref:`gui-chapter`.
