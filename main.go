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
	"strings"

	"github.com/charmbracelet/bubbles/textarea"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/lipgloss"
)

// role distinguishes who said a message, for styling.
type role int

const (
	roleUser role = iota
	roleAI
	roleSystem
)

// chatMessage is a single turn in the conversation history.
type chatMessage struct {
	role role
	text string
}

// Input box auto-grows with content (in lines) between these bounds, so
// the cursor's current line is always visible — no internal textarea
// scrolling to keep in sync.
const (
	minInputHeight = 3
	maxInputHeight = 8
)

// startupHelp is printed as a system message when the program starts, so
// the key bindings are visible (and scrollable, since it's just part of
// the normal message history) without needing to remember the header hint.
const startupHelp = "Key bindings:\n" +
	"  Enter             send message\n" +
	"  Up / Down         move cursor within the input box\n" +
	"  Ctrl+N / Ctrl+J   insert a newline\n" +
	"  Tab               autocomplete\n" +
	"  Ctrl+L            clear screen\n" +
	"  Ctrl+C / Esc      quit\n" +
	"  PgUp / PgDn       scroll history"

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

// styles
var (
	headerStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("14")). // cyan
			Padding(0, 1)

	hintStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("240"))

	userLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("11")) // yellow

	aiLabelStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("10")) // green

	sysLabelStyle = lipgloss.NewStyle().
			Foreground(lipgloss.Color("13")) // magenta

	lineCountStyle = lipgloss.NewStyle().
			Bold(true).
			Foreground(lipgloss.Color("3")) // amber — draws the eye when input overflows

	inputBoxStyle = lipgloss.NewStyle().
			Border(lipgloss.RoundedBorder()).
			BorderTop(false). // top border is hand-drawn in renderInputTopBorder
			BorderForeground(lipgloss.Color("240")).
			Padding(0, 1)

	viewportBoxStyle = lipgloss.NewStyle().
				Padding(0, 1)
)

// model is the bubbletea application state.
type model struct {
	viewport viewport.Model
	textarea textarea.Model
	messages []chatMessage
	respond  func(string) string // pluggable — swap for a real Claude API call
	ready    bool
	width    int
	height   int
}

// newModel wires up the UI. Pass your real AI call as respond; a stub
// echo is used if nil.
func newModel(respond func(string) string) model {
	if respond == nil {
		respond = func(in string) string { return "echo: " + in }
	}

	ta := textarea.New()
	ta.Placeholder = "Type a message… (Enter=send · Ctrl+N/Ctrl+J=newline · Tab=autocomplete · Esc=quit)"
	ta.ShowLineNumbers = false
	ta.SetHeight(3)
	ta.Focus()

	return model{
		textarea: ta,
		respond:  respond,
		messages: []chatMessage{
			{role: roleSystem, text: "session started"},
			{role: roleSystem, text: startupHelp},
		},
	}
}

func (m model) Init() tea.Cmd {
	return textarea.Blink
}

// submit sends the current input box contents as a user message and
// appends the AI's reply.
func (m *model) submit() {
	input := strings.TrimSpace(m.textarea.Value())
	if input == "" {
		return
	}
	m.messages = append(m.messages, chatMessage{role: roleUser, text: input})

	// In a real agent, stream tokens in here instead of blocking for the
	// full reply — append partial text and call m.viewport.SetContent on
	// each chunk rather than waiting for respond() to return.
	reply := m.respond(input)
	m.messages = append(m.messages, chatMessage{role: roleAI, text: reply})

	m.textarea.Reset()
	m.resizeInput()
	m.viewport.SetContent(m.renderHistory())
	m.viewport.GotoBottom()
}

// clearScreen resets the visible conversation history (Ctrl+L). It
// doesn't touch the input box contents.
func (m *model) clearScreen() {
	m.messages = []chatMessage{{role: roleSystem, text: "screen cleared"}}
	m.viewport.SetContent(m.renderHistory())
	m.viewport.GotoTop()
}

// autocomplete completes the last whitespace-delimited token in the
// input box against autocompleteCandidates (Tab). If exactly one
// candidate matches the prefix, it's filled in; ambiguous or empty
// matches are left alone. This is a stub — wire it to your agent's real
// command/tool list, file paths, or symbol index as needed.
func (m *model) autocomplete() {
	val := m.textarea.Value()
	if val == "" {
		return
	}

	splitAt := strings.LastIndexAny(val, " \n\t") + 1
	prefix := val[splitAt:]
	if prefix == "" {
		return
	}

	var match string
	matches := 0
	for _, c := range autocompleteCandidates {
		if strings.HasPrefix(c, prefix) {
			match = c
			matches++
		}
	}
	if matches != 1 {
		return // no match, or ambiguous — leave input untouched
	}

	m.textarea.SetValue(val[:splitAt] + match)
}

// recalcViewportHeight fits the history viewport into whatever space is
// left after the header and the current (possibly grown) input box.
func (m *model) recalcViewportHeight() {
	if !m.ready {
		return
	}
	headerHeight := 1
	inputHeight := m.textarea.Height() + 2 // + border/padding
	vpHeight := m.height - headerHeight - inputHeight - 2
	if vpHeight < 1 {
		vpHeight = 1
	}
	m.viewport.Height = vpHeight
}

// resizeInput grows or shrinks the input box to fit its current line
// count, clamped to [minInputHeight, maxInputHeight]. This is what keeps
// the cursor's line always visible: rather than relying on the
// textarea's internal scroll-to-cursor behavior (which InsertString
// doesn't reliably trigger), the box simply becomes tall enough to show
// everything typed so far.
func (m *model) resizeInput() {
	lines := strings.Count(m.textarea.Value(), "\n") + 1
	h := lines
	if h < minInputHeight {
		h = minInputHeight
	}
	if h > maxInputHeight {
		h = maxInputHeight
	}
	if h == m.textarea.Height() {
		return
	}
	m.textarea.SetHeight(h)
	m.recalcViewportHeight()
}

func (m model) renderHistory() string {
	var b strings.Builder
	for i, msg := range m.messages {
		if i > 0 {
			b.WriteString("\n\n")
		}
		switch msg.role {
		case roleUser:
			b.WriteString(userLabelStyle.Render("you") + "\n" + msg.text)
		case roleAI:
			b.WriteString(aiLabelStyle.Render("ai") + "\n" + msg.text)
		case roleSystem:
			b.WriteString(sysLabelStyle.Render("· " + msg.text))
		}
	}
	return b.String()
}

func (m model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		m.width = msg.Width
		m.height = msg.Height

		headerHeight := 1
		inputHeight := m.textarea.Height() + 2 // + border/padding
		vpHeight := msg.Height - headerHeight - inputHeight - 2
		if vpHeight < 1 {
			vpHeight = 1
		}

		if !m.ready {
			m.viewport = viewport.New(msg.Width-2, vpHeight)
			m.viewport.SetContent(m.renderHistory())
			m.ready = true
		} else {
			m.viewport.Width = msg.Width - 2
			m.viewport.Height = vpHeight
		}
		m.textarea.SetWidth(msg.Width - 4)
		m.viewport.GotoBottom()
		return m, nil

	case tea.KeyMsg:
		switch msg.String() {
		case "ctrl+c", "esc":
			return m, tea.Quit

		case "enter":
			m.submit()
			return m, nil // fully handled — don't let textarea insert a newline

		case "ctrl+n", "ctrl+j":
			m.textarea.InsertString("\n")
			m.resizeInput()
			return m, nil

		case "tab":
			m.autocomplete()
			m.resizeInput()
			return m, nil

		case "ctrl+l":
			m.clearScreen()
			return m, nil

		case "pgup", "pgdown":
			var vpCmd tea.Cmd
			m.viewport, vpCmd = m.viewport.Update(msg)
			return m, vpCmd
		}

		// Everything else — regular typing, backspace, and Up/Down for
		// cursor movement within the input — goes to the textarea. Up/Down
		// deliberately are NOT routed to the viewport: per the bindings
		// above they navigate lines inside the input box, and PgUp/PgDn is
		// the dedicated way to scroll history.
		var taCmd tea.Cmd
		m.textarea, taCmd = m.textarea.Update(msg)
		m.resizeInput()
		return m, taCmd

	case tea.MouseMsg:
		// Bonus: mouse wheel still scrolls history, doesn't conflict with
		// the keyboard bindings above.
		var vpCmd tea.Cmd
		m.viewport, vpCmd = m.viewport.Update(msg)
		return m, vpCmd
	}

	return m, nil
}

// renderHeader builds the static top bar: title on the left, key-binding
// hints on the right. (The line-count indicator lives in the input box's
// own top border now — see renderInputTopBorder.)
func (m model) renderHeader() string {
	title := headerStyle.Render("AI Coding Agent")
	hintText := hintStyle.Render("  Enter=send · Ctrl+N/Ctrl+J=newline · Tab=autocomplete · Ctrl+L=clear · PgUp/PgDn=scroll · Esc=quit")
	return title + hintText
}

// renderInputTopBorder hand-draws the input box's top border line so a
// label can be spliced into the middle of it — lipgloss's built-in
// border rendering has no way to embed content in the border itself.
// bodyWidth is the full rendered width of the box below (borders +
// padding + content), measured via lipgloss.Width so the two lines up
// exactly regardless of terminal width.
func (m model) renderInputTopBorder(bodyWidth int) string {
	b := lipgloss.RoundedBorder()
	borderStyle := lipgloss.NewStyle().Foreground(lipgloss.Color("240"))
	innerWidth := bodyWidth - lipgloss.Width(b.TopLeft) - lipgloss.Width(b.TopRight)
	if innerWidth < 0 {
		innerWidth = 0
	}

	lineCount := strings.Count(m.textarea.Value(), "\n") + 1
	if lineCount <= maxInputHeight {
		mid := borderStyle.Render(strings.Repeat(b.Top, innerWidth))
		return borderStyle.Render(b.TopLeft) + mid + borderStyle.Render(b.TopRight)
	}

	label := lineCountStyle.Render(fmt.Sprintf(" ^ %d lines ", lineCount))
	labelW := lipgloss.Width(label)

	leftFill := 1 // small gap after the corner instead of centering
	rightFill := innerWidth - leftFill - labelW
	if rightFill < 0 {
		rightFill = 0
	}

	return borderStyle.Render(b.TopLeft) +
		borderStyle.Render(strings.Repeat(b.Top, leftFill)) +
		label +
		borderStyle.Render(strings.Repeat(b.Top, rightFill)) +
		borderStyle.Render(b.TopRight)
}

func (m model) View() string {
	if !m.ready {
		return "initializing…"
	}

	header := m.renderHeader()

	inputBody := inputBoxStyle.Render(m.textarea.View())
	inputTop := m.renderInputTopBorder(lipgloss.Width(inputBody))
	inputBlock := lipgloss.JoinVertical(lipgloss.Left, inputTop, inputBody)

	return lipgloss.JoinVertical(
		lipgloss.Left,
		header,
		viewportBoxStyle.Render(m.viewport.View()),
		inputBlock,
	)
}

func main() {
	m := newModel(func(input string) string {
		// TODO: replace with a real call, e.g.:
		//   resp := callClaude(input)
		//   return resp
		return "you said:\n" + input
	})

	p := tea.NewProgram(m, tea.WithAltScreen(), tea.WithMouseCellMotion())
	if _, err := p.Run(); err != nil {
		fmt.Println("error running program:", err)
	}
}
