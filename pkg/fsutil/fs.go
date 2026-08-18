package fsutil

import (
	"fmt"
	"os"
	"path/filepath"
)

// EnsureDir ensures that the directory at path exists.
func EnsureDir(dirPath string) error {
	if dirPath == "" || dirPath == "." {
		return nil
	}
	return os.MkdirAll(dirPath, 0755)
}

// EnsureParentDir ensures that the parent directory of targetFilePath exists.
func EnsureParentDir(targetFilePath string) error {
	dir := filepath.Dir(targetFilePath)
	return EnsureDir(dir)
}

// FileExists returns true if a regular file or directory exists at the path.
func FileExists(path string) bool {
	_, err := os.Stat(path)
	return err == nil
}

// WriteFile writes content to targetPath, automatically creating any missing parent directories.
func WriteFile(targetPath, content string) error {
	if err := EnsureParentDir(targetPath); err != nil {
		return fmt.Errorf("failed to create directory for %s: %w", targetPath, err)
	}
	return os.WriteFile(targetPath, []byte(content), 0644)
}
