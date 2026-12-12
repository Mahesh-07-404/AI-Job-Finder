# M30 Bounded diagnostic runtime · low level design

The worker registers two dependent steps and passes a typed proposal callback into the runtime. The dependent finish step receives the persisted read checkpoint. Workflow lease, cancellation and timeout still apply.
