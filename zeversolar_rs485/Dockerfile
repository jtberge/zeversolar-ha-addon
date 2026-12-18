ARG BUILD_FROM
FROM ${BUILD_FROM}

WORKDIR /opt/zeversolar

COPY requirements.txt ./
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir --upgrade pip setuptools \
    && pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY run.sh /run.sh
RUN chmod a+x /run.sh

CMD ["/run.sh"]
