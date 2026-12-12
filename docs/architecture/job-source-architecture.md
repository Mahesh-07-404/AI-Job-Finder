# Job source architecture

The operator queues an opaque approved board ID. The connector reads one bounded Greenhouse response using the existing pinned HTTPS transport. The normalized observations and sync result are committed by the durable worker.
