# M53 Deployment engineering · container architecture

Dedicated Docker contexts exclude secrets and unrelated files. API and web processes run as non-root users. The smoke runner uses isolated registry images, loopback ephemeral ports and a local Docker engine.
