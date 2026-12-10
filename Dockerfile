# Run the agent inside a container: the strongest isolation for untrusted repositories.
#   docker build -t sweagent .
#   docker run --rm --network none -v "$PWD/target-repo:/repo:ro" -v "$PWD/out:/out" \
#       -e ANTHROPIC_API_KEY sweagent solve --repo /repo --issue-file /repo/issue.md --out /out
# (Use the default network when the model API / GitHub must be reachable.)
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* \
    && useradd -m agent
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY examples ./examples
COPY benchmarks ./benchmarks
RUN pip install --no-cache-dir ".[anthropic]" pytest
USER agent
ENTRYPOINT ["sweagent"]
CMD ["demo"]
