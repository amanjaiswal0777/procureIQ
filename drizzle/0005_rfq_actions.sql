ALTER TABLE rfq DROP CONSTRAINT rfq_state_check;
ALTER TABLE rfq ADD CONSTRAINT rfq_state_check CHECK (state IN ('draft','open','closed','awarded','cancelled','deleted'));
ALTER POLICY mcp_demo_rfq ON rfq USING (org='demo' AND demo AND state<>'deleted');
DROP POLICY mcp_submitted_quote ON quote;
CREATE POLICY mcp_submitted_quote ON quote FOR SELECT USING (EXISTS (
    SELECT 1 FROM rfq r WHERE r.id=quote.rfq AND r.org='demo' AND r.demo
    AND r.state IN ('open','closed','awarded','cancelled')
));
