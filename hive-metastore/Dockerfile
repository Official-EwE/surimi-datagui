FROM apache/hive:4.0.0

USER root

# Install wget for downloading JARs
RUN apt-get update && apt-get install -y wget && rm -rf /var/lib/apt/lists/*

# Download Hadoop AWS and S3A dependencies
# These JARs are required for S3/MinIO support via s3a:// protocol
RUN mkdir -p /opt/hadoop/share/hadoop/tools/lib

# Hadoop AWS library (includes S3A filesystem)
RUN wget -q https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar \
    -O /opt/hadoop/share/hadoop/tools/lib/hadoop-aws-3.3.4.jar

# AWS SDK for Java (required by hadoop-aws)
RUN wget -q https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar \
    -O /opt/hadoop/share/hadoop/tools/lib/aws-java-sdk-bundle-1.12.262.jar

# PostgreSQL JDBC driver for Hive metastore
RUN wget -q https://repo1.maven.org/maven2/org/postgresql/postgresql/42.5.0/postgresql-42.5.0.jar \
    -O /opt/hive/lib/postgresql-42.5.0.jar

# Set environment to include these JARs in Hadoop classpath
ENV HADOOP_CLASSPATH=/opt/hadoop/share/hadoop/tools/lib/*:$HADOOP_CLASSPATH

# Create hadoop conf directory for core-site.xml
RUN mkdir -p /opt/hadoop/conf

# Add entrypoint script for templated hive-site.xml
COPY entrypoint.sh /opt/hive/entrypoint.sh
RUN chmod +x /opt/hive/entrypoint.sh

# Allow the hive user to render hive-site.xml at runtime
RUN chown -R hive:hive /opt/hive/conf

# Switch back to hive user
USER hive
