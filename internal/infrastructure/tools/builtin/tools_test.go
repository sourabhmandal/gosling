package builtin_test

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	toolinfra "github.com/sambhavlabs/gosling/internal/infrastructure/tools/builtin"
)

func TestFileTools(t *testing.T) {
	tempDir := t.TempDir()

	writeTool := toolinfra.NewWriteFileTool(tempDir)
	readTool := toolinfra.NewReadFileTool(tempDir)

	// Write file test
	testContent := "package main\n\nfunc main() {}\n"
	writeArgs := `{"path":"src/test.go","content":"` + strings.ReplaceAll(testContent, "\n", "\\n") + `"}`

	res, err := writeTool.Execute(context.Background(), writeArgs)
	if err != nil {
		t.Fatalf("unexpected error executing write_file: %v", err)
	}
	if res.IsError {
		t.Fatalf("write_file returned error: %s", res.Content)
	}

	// Verify file on disk
	diskPath := filepath.Join(tempDir, "src", "test.go")
	if _, err := os.Stat(diskPath); err != nil {
		t.Fatalf("expected file on disk at %s", diskPath)
	}

	// Read file test
	readArgs := `{"path":"src/test.go"}`
	readRes, err := readTool.Execute(context.Background(), readArgs)
	if err != nil {
		t.Fatalf("unexpected error executing read_file: %v", err)
	}
	if readRes.IsError {
		t.Fatalf("read_file returned error: %s", readRes.Content)
	}
	if readRes.Content != testContent {
		t.Errorf("expected read content %q, got %q", testContent, readRes.Content)
	}
}

func TestExecCommandTool(t *testing.T) {
	tempDir := t.TempDir()
	execTool := toolinfra.NewExecCommandTool(tempDir, 5*time.Second)

	args := `{"command":"echo 'hello from gosling'"}`
	res, err := execTool.Execute(context.Background(), args)
	if err != nil {
		t.Fatalf("unexpected error executing command: %v", err)
	}
	if res.IsError {
		t.Fatalf("exec command returned error result: %s", res.Content)
	}
	if !strings.Contains(res.Content, "hello from gosling") {
		t.Errorf("expected output to contain 'hello from gosling', got: %s", res.Content)
	}
}
