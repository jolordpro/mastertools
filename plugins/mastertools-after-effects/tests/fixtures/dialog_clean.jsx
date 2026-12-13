function main() {
    var f = new File("a.aep");
    if (f.exists && f.readonly) throw new Error("locked");
    app.project.save(f);
}
H.run("main", main);
