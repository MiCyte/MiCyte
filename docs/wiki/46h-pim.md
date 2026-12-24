# Client Portal (formerly PIM)

> Status: as-built
>
> [← Overview](00-overview-and-glossary.md) · [All applications](46-the-applications-as-built.md)

Client Portal is a hosted client's own application for its account, its website and its mail, run on the client's instance against the ports the client's binding permits.

| | |
|---|---|
| Package | `pim`, version 0.5.4, label Client Portal |
| Kind | App. Hub tool `pim_overview` |
| For | The client who owns the instance. It is not the operator's view of the client |
| Own sandbox | Yes. Its namespace is copied from the instance's own core anchor at install (`""`, inherit) |
| Ports | Employs `email_provider` and `site_hosting` |
| Preview | [Demo](https://micyte.com/demo?gadget=pim) |

## What it turns on

Installing exposes two tools, `pim_overview` (the hub) and `pim_design`, and provisions the app sandbox with two documents:

- `contacts` (archetype `natural_entity_profile`): people who signed up on the client's website. Same archetype as a Quiar client, different record.
- `donations` (archetype `invoice`): gifts given through the client's website.

The hub's strip is four tabs: Home, Website, Email, Payment (since 0.5.3; the tabs below are the same, and their ids are unchanged). Website holds the site's own tabs and Payment holds the money taken through it. A head whose tabs are drawn lists them in a row under the strip while one of them is open. It opens on its first drawn tab (Website on Analytics) and reopens on the one last opened; a head with only one drawn is that tab. A tab whose port is not bound states that it is not, and why, instead of showing an empty table.

| Tab (id) | Under | Drawn when | Content |
|---|---|---|---|
| Home (`home`) | — | Always; default | The account's figures, what its records and site use against the plan's storage, the plan, and the tabs that are not set up yet |
| Analytics (`analytics`) | Website (opens on it) | `site_hosting` | Visits to the instance's own site and, where the host keeps a search source, how the site was found in search |
| Design (`site`) | Website | `site_hosting` | The pages the site serves and the images it uses |
| Authoring (`design`) | Website | `site_hosting` | `pim_design`. Two views: Writing (the articles as a list of cards, each its title, its first line, a badge for what became of it and its date, with New article beside the heading; each article's page carries its versions and the publish, retire and send actions) and Contacts (the website's sign-ups, each switchable on or off the mailing list) |
| Files (`resources`) | Website | Always | Images, documents and profiles kept beside the site. The tab was labelled Resources until 0.5.2; its id is unchanged |
| Domain (`domain`) | Website | The account keeps a domain | The domain and what is served at it |
| Email (`email`) | — | `email_provider` | Three views in one segmented control: Addresses, Spam, Held for review. Addresses says once what the mailboxes share ("All four forward to … and can send as themselves"), then lists them, one row each with its stage as a badge; a row opens its address, where forwarding is changed and the setup email is sent. The newsletter's address is a block of its own under the list: it is not a mailbox |
| Payment (`payment`) | Payment | Always | What the site has taken, and the payment processor account connected to it |
| Donations (`donations`) | Payment | The instance keeps a `donations` document | Gifts given through the site |

Each tab can be switched off per instance. The switches are read from the instance's `pim_features` document and, where none exists, from `installed_packages.pim.installs[*].features` in its configuration. Unknown ids are ignored. The retired ids `newsletter`, `contacts` and `storage` are not reused.

## The Home tab

Read top to bottom. A section with nothing to say is not drawn.

| Section | What it shows |
|---|---|
| Your account | Figures. Visitors in the latest month opens Analytics and files opens Files; documents opens nothing. An account that holds services also sees what it pays a month, its services, trial days left and its balance |
| Storage | Records, then website files, each against what the plan includes ("118.3 MB of 200 MB", "59% used"). A half the plan does not include shows its size and one sentence, and no bar |
| Plan | The plan in a sentence, then the trial, the card on file and the balance where the account has them. On a free account **See plans** opens the two plans and the upgrade request under the sentence, where the host offers that door. A host offers none to its own shell or to the phone app |
| Services | Drawn when the account holds services, or its books could not be read |
| Not set up yet | The tabs that are switched on and not configured, by name. The operator's view of the same app adds the reason under each name |

## What it reads and writes

- Article bodies are not datum documents. A MOS writing holds 4,096 printable-ASCII characters and articles routinely exceed that, so the writing lives in the site and is read and written through `site_hosting`.
- Port status (bound, granted) is read from the instance's configuration. Client Portal does not probe a port to draw a tab.
- Client Portal's tools declare no datum writes of their own; their effects are the port operations below.

## Ports

| Port | Operations declared |
|---|---|
| `email_provider` | `mailbox.list`, `message.fetch`, `alias.list`, `forwarding.set`, `identity.verify_request`, `identity.remind`, `held.deliver` |
| `site_hosting` | `page.list`, `article.publish`, `article.retire`, `analytics.read`, `content.replace`, `asset.upload`, `article.send`, `contact.set_subscription` |

On an instance hosted by FND both are filled by [FND Service](46f-fnd-service.md). Client Portal employs `held.deliver` rather than `message.forward`, so it can release held mail without being able to forward mail anywhere.

## The Analytics tab

Four views: Overview, Months, Visitors and Campaigns, chosen with one segmented control under the app's tabs. Overview is read in sections, each chart under its own heading.

| Section | What it shows | Where the figures come from |
|---|---|---|
| The figures first | The latest month's visitors and pages read, each beside the month before; and, with a search source, how often the site was shown and visited from search in the last 28 days | The instance's `analytics` document and the host's rollup |
| Visitors by month, How people arrived | A column per month for the latest twelve (also the control that picks the month the other views read), with the span they cover beside the heading; and how visitors arrived | Counted by the host as people arrive |
| Found on (the engine) | How often the site was shown in results, the visits that followed, the share clicked and the average place; showings week by week; the searches typed and the pages shown | The search engine's own figures, read by the host once a day. They settle about two days late and count people who saw the site whether or not they came, so they are not added to the visitor counts |
| Most read pages, Where they came from | Pages opened and where visitors came from | Counted by the host |
| Devices, People and machines, and what follows | Devices, people against automated traffic, interests, and pages visits ended on | Counted by the host |

A month still running is said to be: the strip's note reads "December is month to date", and the figures for it are labelled "so far" and set beside no earlier month. The day is the host's rollup's own last day.

The search section is drawn only when the host keeps a search source. A site the host has not connected says so; a site connected a few days ago says the engine has no figures yet. A ranking is drawn in one colour, and a chart holds one measure.

## Status

Built and published. A demo exists.

## Source

- [`micyte/tools/pim_overview.py`](../../micyte/tools/pim_overview.py): the hub and its tab table (`FEATURES`)
- [`micyte/tools/pim_design.py`](../../micyte/tools/pim_design.py): Authoring
- [`micyte/tools/_packages.py`](../../micyte/tools/_packages.py): `_pim_package`
