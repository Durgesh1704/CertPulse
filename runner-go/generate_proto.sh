#!/usr/bin/env bash
# generate_proto.sh
#
# Compiles proto/runner_service.proto into Go gRPC stubs.
# Requires protoc (brew install protobuf — already done in Milestone 4)
# plus the Go protoc plugins (installed below if missing).

set -euo pipefail

if ! command -v protoc-gen-go &> /dev/null; then
  echo "Installing protoc-gen-go..."
  go install google.golang.org/protobuf/cmd/protoc-gen-go@latest
fi

if ! command -v protoc-gen-go-grpc &> /dev/null; then
  echo "Installing protoc-gen-go-grpc..."
  go install google.golang.org/grpc/cmd/protoc-gen-go-grpc@latest
fi

# The Go plugins install to $(go env GOPATH)/bin — make sure protoc can find them.
export PATH="$PATH:$(go env GOPATH)/bin"

mkdir -p proto/runnerpb

protoc \
  -I proto \
  --go_out=proto/runnerpb --go_opt=paths=source_relative \
  --go-grpc_out=proto/runnerpb --go-grpc_opt=paths=source_relative \
  proto/runner_service.proto

echo "Generated stubs in proto/runnerpb/"
