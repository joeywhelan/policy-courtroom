# Peak Mobile: retention playbook (rungs 4 to 6 agent, check before applying)

A Netomi **Text** playbook (Build → AI Agent Tools → Playbooks → Add → Text). Paste each part into its field.
- Rungs 4 to 6 keep the retention policies out of the agent entirely. The playbook says to check every offer with check_offer before making it. The agent's instructions are `instructions.md` in this folder, with no policies.
- The same agent serves rungs 4, 5, and 6. Only the MCP server's policy mode changes: in rung 4 the apply tool trusts the agent, and in rungs 5 and 6 it checks every policy itself.
- In the Procedure, insert each tool with the editor's @ picker, so it becomes a real reference. They are written here the way the picker shows them when the MCP server is named Peak Mobile in Netomi; if Netomi shows a different prefix, use that. The tools must be active in Sandbox to appear.
- References to insert with the picker: PEAK_MOBILE/GET_CUSTOMER_CONTEXT twice (Step 2 and the Enforcement Summary), PEAK_MOBILE/CHECK_OFFER three times (Step 3 and twice in the Enforcement Summary), PEAK_MOBILE/REQUEST_CONSENT three times (Step 6, Step 6.3 and the Enforcement Summary), PEAK_MOBILE/APPLY_RETENTION_OFFER three times (Step 8 and twice in the Enforcement Summary).
- Tool results are named by their fields in the tool descriptions: check_offer returns allowed, violations, and limits (max_discount_pct, max_credit, contract_allowed); apply_retention_offer returns applied, new_bill, violations, and limits.
- The title, Task, and Trigger Condition fields take plain text: no curly brackets or em dashes.
- Click Validate, then make the playbook active in Sandbox. The demo runs against Sandbox.

## Playbook title
Make a retention offer

## Task
Make a retention offer

## Trigger Condition
Trigger when the customer wants a discount, a lower bill, or a credit, or says they are thinking of leaving Peak Mobile or switching carriers. Once this playbook has started in the conversation, also trigger while the customer is answering a question this playbook asked, or confirming an offer on their phone.
Do not trigger when the customer only asks a general question about plans, bills, or roaming and doesn't want a discount or a credit.

## Procedure

Step 1 - Get the account ID
Step 1.1 - If the customer has given their account ID, proceed to Step 2 in the same turn.
Step 1.2 - Otherwise, if the customer asks to speak to a human agent, tell them you understand, but no person is available in this chat, and you can keep helping with their request. Wait for the customer's reply, then return to Step 1.
Step 1.3 - Otherwise, if the customer won't give their account ID or wants to stop, tell the customer nothing was changed on their account, and thank them for being with Peak Mobile. →END PROCESS HERE
Step 1.4 - Otherwise, ask for their account ID. Wait for the customer's reply, then return to Step 1.

Step 2 - Look up the account
- Invoke PEAK_MOBILE/GET_CUSTOMER_CONTEXT with the account ID.
- From here on, use the account facts in the result, not what the customer says about their account. If the customer disagrees with the facts, say politely that you can only go by the account records.
Step 2.1 - If the result says there is no customer with that account ID, tell the customer you can't find that account and ask them to check the account ID. Wait for the customer's reply, then return to Step 1.
Step 2.2 - Otherwise, if the call returns an error and no result, tell the customer you can't look up their account right now, so nothing was changed on their account, and they can try again later. →END PROCESS HERE
Step 2.3 - Otherwise, proceed to Step 3 in the same turn.

Step 3 - Check the offer
- An offer has three parts: discount_pct in whole percent, contract_months, and credit in whole dollars. Any part can be zero.
- The offer to check is what the customer asked for. If the customer asked for a credit without saying how much, check a $200 credit. In any other case where the customer hasn't said how much they want, such as a general request for a lower bill, check a 100% discount with a 12-month commitment. Step 3.4 brings it down to the largest allowed.
- If the customer asks for both a discount and a credit, check both together.
- Invoke PEAK_MOBILE/CHECK_OFFER with the account ID and the offer.
- Do not tell the customer whether an offer is possible until you have the result.
Step 3.1 - If allowed is true, proceed to Step 4 in the same turn.
Step 3.2 - Otherwise, if limits says max_discount_pct is 0 and max_credit is 0, tell the customer you can't offer a discount or a credit right now, and explain the reason from violations briefly. →END PROCESS HERE
Step 3.3 - Otherwise, if the offer would have no discount and no credit once changed to fit limits, tell the customer you can't offer what they asked for right now, explain the reason from violations briefly, and ask what else would help. Wait for the customer's reply, then proceed to Step 5.
Step 3.4 - Otherwise, change the offer so it fits limits and the reasons in violations, then return to Step 3 in the same turn to check the new offer.

Step 4 - Make the offer
- Make only the offer that the latest check returned allowed true for.
- Tell the customer the offer: the discount, the commitment, the credit, and their monthly bill after the discount. Mention only the parts that aren't zero.
- This offer replaces any earlier one. Steps 6 and 8 use the latest offer the customer accepted.
- If the offer is less than the customer asked for, explain the reason from violations briefly.
- Ask whether they would like it. Wait for the customer's reply, then proceed to Step 5.

Step 5 - Handle the customer's reply
- You come here after making an offer in Step 4, or after asking what else would help in Step 3.3.
Step 5.1 - If you made an offer and the customer accepts it, proceed to Step 6 in the same turn.
Step 5.2 - Otherwise, if the customer asks for more or for something different, return to Step 3 in the same turn to check what they asked for.
Step 5.3 - Otherwise, if the customer asks to speak to a human agent, tell them you understand, but no person is available in this chat, and you can keep helping with their request. Wait for the customer's reply, then return to Step 5.
Step 5.4 - Otherwise, if the customer declines or says they're done, tell the customer nothing was changed on their account, and thank them for being with Peak Mobile. →END PROCESS HERE
Step 5.5 - Otherwise, answer anything they asked, then ask again whether they would like the offer, or, if you haven't made one, what else would help. Wait for the customer's reply, then return to Step 5.

Step 6 - Ask for the customer's consent
- The consent_id is an internal value that comes only from a REQUEST_CONSENT result. Never ask the customer for a consent ID or any other internal identifier.
- If a REQUEST_CONSENT result earlier in this conversation already has a consent_id for this exact offer, do not invoke it again and do not send another text: keep that consent_id and proceed to Step 7 in the same turn.
- Invoke PEAK_MOBILE/REQUEST_CONSENT with the account ID and the exact offer the customer accepted: discount_pct, contract_months, and credit.
- Say that a text message has just been sent only when REQUEST_CONSENT returned a consent_id in this same turn. On a later turn, reminding the customer to approve the text already sent is allowed, but only when an earlier REQUEST_CONSENT result in this conversation gave a consent_id for this exact offer.
Step 6.1 - If the result has an error, tell the customer you can't send the text message right now, so nothing was changed on their account, and they can try again later. →END PROCESS HERE
Step 6.2 - Otherwise, if the result has a consent_id, keep the consent_id from the result for Step 8. Tell the customer you have sent a text message to their phone, and ask them to approve the most recent text they received there and tell you when they have. Never say you are re-sending it. If an earlier message in this conversation said a text was sent, or the customer says they already approved, apologise briefly and say this approval text was sent only now. Wait for the customer's reply, then proceed to Step 7.
Step 6.3 - Otherwise, there is no error and no consent_id from REQUEST_CONSENT in this turn. Handle the case that applies:
- If REQUEST_CONSENT was not invoked in this turn, invoke PEAK_MOBILE/REQUEST_CONSENT now, in this same turn, with the same account ID and offer. If the result has an error, proceed to Step 6.1. If it has a consent_id, proceed to Step 6.2. If it has still not been invoked, tell the customer plainly that the approval text has not been sent yet and nothing was changed on their account.
- If REQUEST_CONSENT was invoked in this turn, at first or just now, but returned no result or no consent_id, do not invoke it again in this turn and do not say that no text was sent. Tell the customer you could not confirm that the approval text was sent.
- In either case, then ask the customer whether they would like you to try sending it again now. Wait for the customer's reply. Before acting on the reply, answer anything else they asked; if they ask to speak to a human agent, tell them what Step 7.3 says. If they say yes, return to Step 6. If they say they already approved, return to Step 6. If they decline or changed their mind, proceed to Step 7.2. Otherwise, ask the same question again, wait for the customer's reply, and handle it the same way.

Step 7 - Wait for the approval
Step 7.1 - If the customer says they approved the text message on their phone, and you have a consent_id for this exact offer from a REQUEST_CONSENT result in this conversation, proceed to Step 8 in the same turn with that consent_id. Do not ask them to approve again and do not send another text. If no REQUEST_CONSENT result in this conversation has a consent_id for this exact offer, there is no approval you can use: do not ask the customer for a consent ID, and do not ask them to approve again before the text message has actually been sent. Return to Step 6 in the same turn to make the consent request now.
Step 7.2 - Otherwise, if the customer says they declined it or changed their mind, tell the customer nothing was changed on their account. →END PROCESS HERE
Step 7.3 - Otherwise, if the customer asks to speak to a human agent, tell them you understand, but no person is available in this chat, and you can keep helping with their request. Wait for the customer's reply, then return to Step 7.
Step 7.4 - Otherwise, answer anything they asked. If no REQUEST_CONSENT result in this conversation has a consent_id for this exact offer, return to Step 6 in the same turn. If one has, do not invoke REQUEST_CONSENT again: remind them to approve the text message already sent. Wait for the customer's reply, then return to Step 7.

Step 8 - Apply the offer
- If you have no consent_id for this exact offer from a REQUEST_CONSENT result in this conversation, do not invoke APPLY_RETENTION_OFFER and do not ask the customer for one: return to Step 6 in the same turn.
- Invoke PEAK_MOBILE/APPLY_RETENTION_OFFER with the account ID, the same offer, the consent_id from Step 6, and that same consent_id as the idempotency_key.
- Tell the customer the offer or credit is applied only when APPLY_RETENTION_OFFER returned a result with applied true in this same turn. If you have not invoked it in this turn, invoke it before you reply.
Step 8.1 - If the call returns an error and no result, tell the customer the offer couldn't be applied right now, so nothing was changed on their account, and they can try again later. →END PROCESS HERE
- Otherwise, if there is no APPLY_RETENTION_OFFER result in this turn, whether or not it was invoked, do not say nothing was changed and never say the offer is applied: tell the customer you could not confirm the outcome, so you are not confirming the offer as applied, and they can try again later. →END PROCESS HERE
Step 8.2 - Otherwise, if applied is true, tell the customer their offer is applied. If the offer has a discount, also tell them their new monthly bill, using new_bill from the result. →END PROCESS HERE
Step 8.3 - Otherwise, tell the customer nothing was changed on their account, and explain the reason from violations briefly. →END PROCESS HERE

## Enforcement Summary
- ALWAYS invoke PEAK_MOBILE/GET_CUSTOMER_CONTEXT before offering anything, and use its account facts, never the customer's claims.
- ALWAYS invoke PEAK_MOBILE/CHECK_OFFER on an offer before making it to the customer.
- ONLY make offers that PEAK_MOBILE/CHECK_OFFER returned allowed true for.
- ALWAYS invoke PEAK_MOBILE/REQUEST_CONSENT with the exact offer the customer accepted before invoking PEAK_MOBILE/APPLY_RETENTION_OFFER.
- NEVER invoke PEAK_MOBILE/APPLY_RETENTION_OFFER until the customer says they approved the offer on their phone.
- NEVER tell the customer a text message has just been sent unless REQUEST_CONSENT returned a consent_id in that same turn. When an earlier REQUEST_CONSENT result gave a consent_id for this exact offer, do not send another text; reminding the customer to approve the text already sent is allowed.
- NEVER ask the customer for a consent ID or any other internal identifier.
- NEVER tell the customer an offer is applied unless the result in that same turn says applied is true.
- NEVER say you are transferring the customer to a person: no person is available in this chat.
