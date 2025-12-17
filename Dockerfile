FROM library/python:3.13.2-bullseye

RUN curl -sSL https://install.python-poetry.org | python3 - --version 2.1.1
ENV PATH=/root/.local/bin:$PATH

WORKDIR /app

COPY pyproject.toml poetry.lock* .
COPY third_party third_party

RUN poetry config virtualenvs.create false
RUN poetry install

COPY . .

CMD ["python3", "main.py"]
