package utils

import (
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// EnsureDir delegates to pkg/fsutil.EnsureParentDir for backwards compatibility.
func EnsureDir(outPath string) error {
	return fsutil.EnsureParentDir(outPath)
}
