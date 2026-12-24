FROM python:3.12-slim
COPY runner.py /runner.py
USER 65532:65532
WORKDIR /tmp
ENTRYPOINT ["python", "-I", "-B", "-S", "/runner.py"]
