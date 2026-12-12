-- A non-identifying W3C parent connects delayed dispatch to the originating span.
alter table hiring.workflow_runs add column traceparent text;
alter table hiring.workflow_runs add constraint workflow_traceparent_format
    check (traceparent ~ '^00-[0-9a-f]{32}-[0-9a-f]{16}-[0-9a-f]{2}$');
