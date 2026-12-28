FROM apache/airflow:3.4.0-python3.12

USER root

RUN apt-get update && \
    apt-get install -y --no-install-recommends openjdk-21-jre-headless procps curl && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Architecture-safe JAVA_HOME symlink (works on both amd64 and arm64)
RUN ln -s $(dirname $(dirname $(readlink -f $(which java)))) /usr/lib/jvm/default-java
ENV JAVA_HOME=/usr/lib/jvm/default-java
ENV PATH="${JAVA_HOME}/bin:${PATH}"

USER airflow

COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt