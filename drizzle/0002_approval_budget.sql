ALTER TABLE approval ADD COLUMN budget_amount numeric(22,2) CHECK(budget_amount>=0);
ALTER TABLE approval ADD COLUMN budget_as_of timestamptz;
ALTER TABLE approval ADD COLUMN budget_reference text;
ALTER TABLE approval ADD COLUMN review_confirmed boolean NOT NULL DEFAULT false;
