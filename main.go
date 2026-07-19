// Split-pane terminal chat UI:
//   - top: scrollable history of user + AI messages (bubbles/viewport)
//   - bottom: multiline input box, always pinned (bubbles/textarea)
//
// Key bindings:
//
//	Enter            send message
//	Up/Down          move cursor within the input box (multiline nav)
//	Ctrl+N / Ctrl+J  insert a newline into the input box
//	Tab              autocomplete
//	Ctrl+L           clear screen
//	Ctrl+C / Esc     quit
//	PgUp/PgDn        scroll history
//
// go get github.com/charmbracelet/bubbletea
// go get github.com/charmbracelet/bubbles
// go get github.com/charmbracelet/lipgloss
package main

import (
	"fmt"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/sambhavlabs/gosling/terminal"
)

// autocompleteCandidates are the slash-commands the input box will
// complete on Tab. Extend this to match your agent's actual tool/command
// set (e.g. mirror repoindex.Tools() names from the agent package).
var autocompleteCandidates = []string{
	"/repo_map",
	"/find_definition",
	"/find_references",
	"/grep_repo",
	"/exit",
}

const startupHelp = "Key bindings:\n" +
	"  Enter             send message\n" +
	"  Up / Down         move cursor within the input box\n" +
	"  Ctrl+N / Ctrl+J   insert a newline\n" +
	"  Tab               autocomplete\n" +
	"  Ctrl+L            clear screen\n" +
	"  Ctrl+C / Esc      quit\n" +
	"  PgUp / PgDn       scroll history"

func main() {
	m := terminal.StartTerminal(startupHelp, autocompleteCandidates)

	p := tea.NewProgram(m, tea.WithAltScreen(), tea.WithMouseCellMotion())
	if _, err := p.Run(); err != nil {
		fmt.Println("error running program:", err)
	}
}
