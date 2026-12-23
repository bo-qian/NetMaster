#!/bin/bash
# Run from the directory containing both verified DMGs.
set -euo pipefail
version=${1:?missing release version}
[[ $version =~ ^[0-9]+\.[0-9]+\.[0-9]+(-beta\.[1-9][0-9]?)?$ ]] || exit 2
hash() { shasum -a 256 "NetMaster-macOS-$1.dmg" | cut -d' ' -f1; }
arm=$(hash arm64)
intel=$(hash x86_64)
cat <<RUBY
cask "netmaster" do
  arch arm: "arm64", intel: "x86_64"
  version "$version"
  sha256 arm: "$arm",
         intel: "$intel"

  url "https://github.com/bo-qian/NetMaster/releases/download/macos-v#{version}/NetMaster-macOS-#{arch}.dmg"
  name "NetMaster"
  desc "Shanghai University campus network assistant"
  homepage "https://github.com/bo-qian/NetMaster"

  installer script: {
    executable: "NetMaster.app/Contents/Resources/setup/install.sh",
    sudo: false,
  }
  uninstall script: {
    executable: "NetMaster.app/Contents/Resources/setup/uninstall.sh",
    args: ["--keep-data"],
    sudo: false,
  }
end
RUBY
