package fsutil_test

import (
	"path/filepath"
	"testing"

	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

func TestFSUtil(t *testing.T) {
	tempDir := t.TempDir()
	targetFile := filepath.Join(tempDir, "a", "b", "c", "file.txt")

	if fsutil.FileExists(targetFile) {
		t.Errorf("file should not exist yet")
	}

	err := fsutil.WriteFile(targetFile, "sample text")
	if err != nil {
		t.Fatalf("unexpected error writing file: %v", err)
	}

	if !fsutil.FileExists(targetFile) {
		t.Errorf("file should exist after writing")
	}
}
