package syscheck

import (
	"context"
	"fmt"
	"os"
	"time"

	"github.com/sambhavlabs/gosling/internal/domain/syscheck"
	infrasyscheck "github.com/sambhavlabs/gosling/internal/infrastructure/syscheck"
	"github.com/sambhavlabs/gosling/pkg/fsutil"
)

// Tool describes a single binary we want to detect on the system.
type Tool = syscheck.ToolSpec

// CheckResult holds the outcome of probing a single Tool.
type CheckResult = syscheck.CheckResult

// Category groups tools under a heading for the report.
type Category = syscheck.Category

// SystemToolsScan executes an environment scan and writes the markdown report to outPath.
func SystemToolsScan(outPath string) {
	scanner := infrasyscheck.NewExecScanner(3 * time.Second)
	categories := infrasyscheck.DefaultCategories()

	ctx, cancel := context.WithTimeout(context.Background(), 60*time.Second)
	defer cancel()

	report := scanner.ScanAll(ctx, categories)
	md := report.Markdown()

	if err := fsutil.WriteFile(outPath, md); err != nil {
		fmt.Fprintf(os.Stderr, "failed to write report: %v\n", err)
		os.Exit(1)
	}

	fmt.Printf("System check complete. Report written to %s\n", outPath)
}
