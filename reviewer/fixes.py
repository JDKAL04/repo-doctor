"""What to look up in the guides, and what to say about a failed check when no AI model answers."""

ALWAYS = ["README project description and purpose", "README installation and usage instructions",
          "README usage examples", "project documentation structure"]

# check: (what to look up, impact, problem, change)
FIXES = {
    "Has a README": (
        "what a README should include", "high", "Visitors can't tell what this is.",
        "Add a README that says what the project does, how to install it and how to use it."),
    "README has install or run steps": (
        "README installation and usage instructions", "high", "Visitors can't tell how to run it.",
        "Add a section with the exact commands to install and start it."),
    "README has a picture": (
        "README banner image or screenshot", "medium", "Visitors have to run it to see what it looks like.",
        "Add a screenshot or a diagram near the top."),
    "README links to files that exist": (
        "README must not have any broken links", "high", "Some links lead nowhere.", "Fix or remove the links."),
    "Has a repo description": (
        "help people find and follow your project", "medium", "Search results and lists show no summary.",
        "Write one sentence in the repo's About box."),
    "Has topics": (
        "repository topics", "low", "People who browse by topic won't find it.",
        "Add a few topics in the repo's About box."),
    "Has a licence": (
        "choosing a license and adding a LICENSE file", "high", "Nobody else may legally reuse the code.",
        "If you want it to be reused, add a LICENSE file. If not, say so in the README."),
    "Has tests": (
        "require tests and other checks to improve the quality of your code", "high", "Nothing shows that it works, or that a change didn't break it.",
        "Add tests for the most important behaviour."),
    "Runs checks automatically": (
        "continuous integration workflow", "medium", "A broken change could go unnoticed.",
        "Run the tests on every push with GitHub Actions."),
    "Lists its dependencies": (
        "documenting dependencies for a reproducible environment", "high", "Others can't tell what it needs.",
        "Add the usual dependency file for the language."),
    "Has a contributing guide": (
        "CONTRIBUTING.md contribution guidelines", "low", "People don't know if or how they can help.",
        "If you want help, add a short CONTRIBUTING.md."),
    "Has a security policy": (
        "security policy private vulnerability reporting", "low",
        "People don't know how to report a security problem privately.", "Add a short SECURITY.md."),
    "Has a release": (
        "about GitHub releases", "low", "There is no marked version to download or refer to.",
        "Publish a release once it is stable."),
    "No secret files": (
        "leaked secrets committed to repository", "high", "Files that usually hold keys are public.",
        "Replace any real keys in them first, then remove the files and add them to .gitignore."),
    "No installed packages or built files": (
        "binary artifacts and large files in repository", "medium", "Files that a tool can make again hide the real code.",
        "Remove them and add them to .gitignore."),
    "No keys or passwords in the code": (
        "secrets in source code", "high", "Anyone can read and use them.",
        "Replace them with new ones first, then load them from environment variables."),
    "No paths from one person's computer": (
        "remove hardcoded paths make code portable", "high", "It can't run anywhere else.",
        "Use paths relative to the project, or let the user choose them."),
    "Errors are not silently ignored": (
        "silent failures error handling", "medium", "When something fails, nobody finds out.",
        "Catch only the error you expect, and log or report the rest."),
    "Debug mode is not switched on": (
        "debug mode disabled in production", "medium", "In production, error pages can show code and settings.",
        "Turn it on through an environment variable, off by default."),
}

CODE_TOPICS = [
    "silent failures error handling", "catching broad exceptions", "input validation",
    "SQL injection parameterized queries", "secrets in source code", "OS command injection",
    "mutable default argument values", "misleading names and comments",
    "check assumptions and give clear error messages", "logging errors and sensitive data"]
CODE_TOPICS_FOR = {
    "JavaScript": ["Node.js security", "cross site scripting output encoding"],
    "TypeScript": ["TypeScript type assertions and any", "cross site scripting output encoding"],
    "Python": ["Python exceptions and resources", "Django security settings"],
}
