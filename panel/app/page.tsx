import { Panel } from "./Panel";

export default function Page() {
  return (
    <>
      <p className="demo">
        Demo. The shop, the numbers and the failures are invented. Everyone who opens this page
        shares the same queue, and tasks disappear after a day.
      </p>
      <header>
        <h1>Holdpoint</h1>
        <p>
          A Python worker takes one task at a time, tries again when it fails, and stops until a
          person approves the result.
        </p>
      </header>
      <Panel />
    </>
  );
}
