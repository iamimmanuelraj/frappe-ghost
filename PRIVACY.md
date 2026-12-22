# Privacy policy for Presence

This policy covers Presence, an app for Frappe published by Immanuel Raj.

## What Presence stores

Presence runs inside your own Frappe site. It stores its rules in that site's database, in Presence Settings: the users, DocTypes, roles and times you choose. It keeps nothing outside your own site and the servers that run it.

Presence's realtime server also keeps, in memory, which documents each open connection is viewing, so it can send each viewer the right list. That goes when the connection closes. It also keeps a random secret in your site's Redis cache, which it shares only with your own web server.

## What Presence uses

To apply those rules, Presence reads who has a document open, the roles of the people viewing it, and the View Log entries that Frappe creates. When View History is on, it deletes the entries of hidden users from your site as they are created. They are not kept anywhere else and can't be brought back.

When you install Presence on a site that still has the Ghost app (15.x or 0.x), Presence reads Ghost's settings once to copy them into Presence Settings. It doesn't change Ghost's data.

## What Presence sends out

Nothing leaves your site. The app has no analytics or tracking, and it doesn't send your data to the publisher or to anyone else. Its realtime handlers talk only to your own site's web server.

## Your host

Whoever hosts your site, such as Frappe Cloud, handles its data under their own privacy policy.

## Deleting the data

Clear the rules in Presence Settings, or uninstall Presence from the site to remove its settings.

## Questions

Open an issue at https://github.com/iamimmanuelraj/presence/issues. Issues are public, so leave personal data out of them.
