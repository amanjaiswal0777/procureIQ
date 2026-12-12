DROP POLICY mcp_released_quote ON quote;
CREATE POLICY mcp_submitted_quote ON quote FOR SELECT USING (
    EXISTS (
        SELECT 1 FROM rfq r
        WHERE r.id = quote.rfq AND r.org = 'demo' AND r.demo
          AND r.state IN ('open', 'closed', 'awarded')
    )
);
