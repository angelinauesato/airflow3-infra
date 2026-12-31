FROM apache/airflow:3.4.0-python3.12

USER root

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        openjdk-21-jre-headless \
        procps \
        curl \
        ca-certificates \
        bzip2 && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Architecture-safe JAVA_HOME symlink
RUN ln -s $(dirname $(dirname $(readlink -f $(which java)))) /usr/lib/jvm/default-java
ENV JAVA_HOME=/usr/lib/jvm/default-java
ENV PATH="${JAVA_HOME}/bin:${PATH}"

# micromamba is only used to build the conda-forge environment below
RUN curl -Ls https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C /usr/local bin/micromamba

# This machine's CPU (AMD Phenom II) has no AVX/SSE4.2, so the PyPI wheels of
# numpy 2.x and pyarrow die with "Illegal instruction". conda-forge builds
# target baseline x86-64 and work here.
RUN micromamba create -y -q -p /opt/pyarrow-env -c conda-forge \
        "python=3.12" \
        "pyarrow=14.0.2" \
        "numpy=1.26.4" \
        "pandas=2.1.4" \
        "scipy=1.13.1" && \
    chmod -R a+rX /opt/pyarrow-env && \
    micromamba clean --all -y

USER airflow

# Airflow's Python (3.12) imports numpy/pandas/pyarrow/scipy from this env;
# the rest of the packages still come from pip below. PYTHONPATH is set in the
# compose file (runtime), not here: during the build it would make the conda
# `pip` shadow Airflow's own pip.
ENV LD_LIBRARY_PATH=/opt/pyarrow-env/lib

COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt && \
    # the Spark provider pulls pyspark-client 4.x, which overwrites the
    # course's pyspark 3.5.9; reinstall the real pyspark
    (pip uninstall -y pyspark-client pyspark || true) && \
    pip install --no-cache-dir --no-deps "pyspark==3.5.9"

USER root

# The base image (Docker Hardened) has no `which` binary, so the JAVA_HOME
# `ln -s` above expands to an empty command (and does not fail the build).
# Create the real link, which is what PySpark uses to find java.
RUN JAVA_BIN="$(readlink -f /usr/bin/java)" && \
    ln -sfn "$(dirname "$(dirname "$JAVA_BIN")")" /usr/lib/jvm/default-java && \
    test -x /usr/lib/jvm/default-java/bin/java

# Drop the conda env's own pip from the PYTHONPATH so `pip` inside the
# containers always resolves to Airflow's pip (conda's pip fails without certifi).
RUN rm -rf /opt/pyarrow-env/lib/python3.12/site-packages/pip \
           /opt/pyarrow-env/lib/python3.12/site-packages/pip-*.dist-info

# dbt (dbt-core + dbt-postgres) in its own venv, isolated from Airflow's deps
COPY requirements-dbt.txt /requirements-dbt.txt
RUN python3 -m venv /opt/dbt-venv && \
    /opt/dbt-venv/bin/pip install --no-cache-dir -r /requirements-dbt.txt && \
    ln -sf /opt/dbt-venv/bin/dbt /usr/local/bin/dbt && \
    chmod -R a+rX /opt/dbt-venv
