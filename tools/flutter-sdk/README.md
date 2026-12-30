# flutter-sdk

`flutter` and `dart` wrappers for `~/.local/bin`. Each engineering profile (dev, qa, design, devops) gets a permanent,
writable Flutter SDK at `~/work/sdk/flutter-<profile>`, so parallel agents don't wait on one SDK lock and nobody
copies the SDK into scratch. Profiles without a copy use the shared SDK at `~/.local/opt/flutter`.

Set up a profile (about 2.3 GB each):

    cp -a ~/.local/opt/flutter ~/work/sdk/flutter-<profile>
    install -m 755 flutter dart ~/.local/bin/

When the pinned Flutter version changes, update the shared SDK and re-copy (or `git checkout` the tag in) each
profile's SDK.
