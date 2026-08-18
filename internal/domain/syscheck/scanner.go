package syscheck

import (
	"context"
)

// Scanner is the domain interface for scanning and probing system tools.
type Scanner interface {
	// ScanCategory inspects all tools in a single category.
	ScanCategory(ctx context.Context, category Category) []CheckResult
	// ScanAll executes checks across all provided categories.
	ScanAll(ctx context.Context, categories []Category) *EnvironmentReport
}
