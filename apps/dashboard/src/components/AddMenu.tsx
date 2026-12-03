"use client";
/** Add menu (PR #32). One job: one "Add" dropdown that opens either the single-mailbox form or the bulk form in a dialog. */
import { useState } from "react";
import { AddSenderModal } from "./AddSenderModal";
import { BulkAddMailboxes } from "./BulkAddMailboxes";
import { Dropdown } from "./Dropdown";
import { Modal } from "./Modal";

export function AddMenu() {
  const [one, setOne] = useState(false);
  const [bulk, setBulk] = useState(false);
  return (
    <>
      <Dropdown label="Add" items={[{ label: "Add New Sender", onSelect: () => setOne(true) }, { label: "Bulk Add Mailboxes", onSelect: () => setBulk(true) }]} />
      <AddSenderModal open={one} onOpenChange={setOne} />
      <Modal open={bulk} title="Bulk Add Mailboxes" onClose={() => setBulk(false)}><BulkAddMailboxes /></Modal>
    </>
  );
}
