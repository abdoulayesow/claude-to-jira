# Changelog

## [0.5.0] - 2026-12-27

First public version.

### Changed
- Claude model: `claude-sonnet-5-6` replaces `claude-sonnet-4-20250514`, which Anthropic retired on 2026-06-15
- Backlog search uses `/rest/api/3/search/jql`, because Atlassian removed the old address
- The interactive menu asks before writing to Jira
- The hosted dashboard refuses to start without a complete login setup. The local one answers this computer only
- Story points are sent only when the Jira field is configured
- The privacy text says what is really stored
- In the chat, Jira issues and comments are created only after the user confirms each one
- RICE scores are always computed by the code
- `PROJECT_NAME` replaces the sample name in Jira titles and labels
- Usage limits are counted per day on the server, and a new guest PIN ends old guest sessions
- The dashboard loads no script from other sites

### Fixed
- A guest could enter another user's account by typing that user's email
- Workflows ignored the usage limit and accepted any parameter
- A Jira failure looked like an empty backlog
- Chats failed after 20 messages
- The status check spent Claude tokens
- Text from a Jira issue, repeated by Claude, could run a script in the dashboard
- An answer without content could create an empty Jira task
- Issues created before a Jira failure were not listed, and a failure could end with a success message
- An image address in an answer could send project data to another site

### Removed
- Invented user numbers and ratings on the login page
- Webinar guide and the documents for the original deployment

## [0.1.0] to [0.4.0] - February 2026

Private versions: six workflows, command line, web dashboard, Google and guest login.
