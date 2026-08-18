package syscheck

// ToolSpec describes a binary or CLI tool to detect and verify on the system.
type ToolSpec struct {
	Name        string   `json:"name"`
	Command     string   `json:"command"`
	VersionArgs []string `json:"version_args"`
}

// Category groups tools under a logical domain (e.g., Languages, CLI, Cloud).
type Category struct {
	Title string     `json:"title"`
	Tools []ToolSpec `json:"tools"`
}

// CheckResult holds the status, path, and version output for a probed tool.
type CheckResult struct {
	Tool      ToolSpec `json:"tool"`
	Installed bool     `json:"installed"`
	Path      string   `json:"path,omitempty"`
	Version   string   `json:"version,omitempty"`
	Error     string   `json:"error,omitempty"`
}
