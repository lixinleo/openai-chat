FROM python:3.13-slim-bookworm

COPY requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . code
WORKDIR /code

EXPOSE 8066

ENTRYPOINT ["python", "manage.py"]
CMD ["runserver", "0.0.0.0:8066"]
