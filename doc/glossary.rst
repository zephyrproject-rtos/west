.. _glossary:

Glossary of Terms
#################

.. glossary::
   :sorted:

   west installation

      An obsolete term for a :term:`west workspace` used prior to west 0.7.

   west manifest

      A YAML file, usually named :file:`west.yml`, which describes projects, or
      the Git repositories which make up a :term:`west workspace`, along with
      additional metadata. See :ref:`west-basics` for general information
      and :ref:`west-manifests` for details.

   west manifest repository

      The Git repository in a :term:`west workspace` which contains the
      :term:`west manifest`. Its location is given by the :ref:`manifest.path
      configuration option <west-config-index>`. See :ref:`west-basics`.
      By design, west never uses git in this repository after ``west init``
      has completed.

   west project

      Each of the entries in a :term:`west manifest`, which describe a Git
      repository that will be cloned and managed by west when working with the
      corresponding :term:`west manifest repository`. See
      :ref:`west-manifests-projects` for additional information.

   west workspace

      A directory tree controlled by a west manifest. It contains - one
      :file:`.west/` configuration subdirectory at the top; - one :term:`west
      manifest repository`; - a number of :term:`west projects <west project>`
      (git clones) listed in the west manifest. A workspace is created using the
      ``west init`` command. ``west topdir`` can then locate the top level of
      the workspace. See :ref:`west-basics` for more information. Note: using
      git to version the top-level (nesting project clones) :ref:`is not
      supported <workspace-as-git-repo>`.
