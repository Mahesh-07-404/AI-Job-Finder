# M53 Deployment engineering · ci cd design

CI runs locked dependency installation, lint, types, gold fixtures, database and restore tests, browser tests and container smoke. The manual rehearsal prepares artifacts and can check the production gate without deploying.
