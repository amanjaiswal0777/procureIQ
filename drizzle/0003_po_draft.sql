CREATE TABLE purchase_order_draft (
  id text PRIMARY KEY,
  rfq text NOT NULL UNIQUE REFERENCES award(rfq),
  actor text NOT NULL REFERENCES member,
  created timestamptz NOT NULL DEFAULT clock_timestamp(),
  payload jsonb NOT NULL
);
