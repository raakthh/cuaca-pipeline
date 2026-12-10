FROM apache/airflow:2.10.4-python3.11

# airflow dikunci versinya agar tidak ikut ter-upgrade saat memasang library proyek
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir "apache-airflow==2.10.4" -r /requirements.txt

ENV PYTHONPATH=/opt/airflow/project \
    PIPELINE_HOME=/opt/airflow/project
