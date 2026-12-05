export default function Home() {
  return (
    <div className="grid h-full place-items-center p-10">
      <div className="max-w-md text-center">
        <h1 className="text-2xl font-semibold text-zinc-100">Sentinals</h1>
        <p className="mt-2 text-zinc-400">
          Pick a repository from the side menu to see its details and open pull requests.
        </p>
      </div>
    </div>
  );
}
