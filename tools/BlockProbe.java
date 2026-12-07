// Asks the Minecraft server's own code about every block state, for
// tools/gen_block_traits.py, which runs it with the server jar and its
// libraries on the class path:
//
//     java -cp SERVER_CLASSES BlockProbe.java OUTPUT.json
//
// For each block it writes the block's Java class, and for each state the
// colour the game draws it on maps and the faces vines (and other multiface
// blocks such as glow lichen) can attach to, by the game's own rule
// (MultifaceBlock.canAttachTo).
//
// The server classes are not obfuscated from Minecraft 26.1, so this
// compiles against them by name. If Mojang renames something it uses, it
// fails to compile, rather than writing wrong data.

import java.io.PrintWriter;
import java.util.ArrayList;
import java.util.List;

import net.minecraft.SharedConstants;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.Bootstrap;
import net.minecraft.world.level.EmptyBlockGetter;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.MultifaceBlock;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;

public class BlockProbe {
    public static void main(String[] args) throws Exception {
        SharedConstants.tryDetectVersion();
        Bootstrap.bootStrap();
        try (PrintWriter out = new PrintWriter(args[0], "UTF-8")) {
            out.println("{");
            boolean firstBlock = true;
            for (Block block : BuiltInRegistries.BLOCK) {
                if (!firstBlock) out.println(",");
                firstBlock = false;
                Class<?> cls = block.getClass();
                while (cls.isAnonymousClass()) cls = cls.getSuperclass();
                out.print(" " + str(BuiltInRegistries.BLOCK.getKey(block).toString())
                          + ": {\"class\": " + str(cls.getSimpleName()) + ", \"states\": [");
                boolean firstState = true;
                for (BlockState s : block.getStateDefinition().getPossibleStates()) {
                    if (!firstState) out.print(",");
                    firstState = false;
                    out.print("\n  {\"properties\": {" + properties(s) + "}, \"map_color\": "
                              + s.getMapColor(EmptyBlockGetter.INSTANCE, BlockPos.ZERO).col
                              + ", \"vine_faces\": [" + vineFaces(s) + "]}");
                }
                out.print("]}");
            }
            out.println("\n}");
        }
    }

    static String properties(BlockState s) {
        List<String> parts = new ArrayList<>();
        for (Property<?> p : s.getProperties()) {
            parts.add(str(p.getName()) + ": " + str(value(s, p)));
        }
        return String.join(", ", parts);
    }

    static <T extends Comparable<T>> String value(BlockState s, Property<T> p) {
        return p.getName(s.getValue(p));
    }

    // The faces of the block a vine next to it can attach to. canAttachTo
    // takes the direction from the vine to the block.
    static String vineFaces(BlockState s) {
        List<String> faces = new ArrayList<>();
        for (Direction face : Direction.values()) {
            if (MultifaceBlock.canAttachTo(EmptyBlockGetter.INSTANCE, face.getOpposite(),
                                           BlockPos.ZERO, s)) {
                faces.add(str(face.getSerializedName()));
            }
        }
        return String.join(", ", faces);
    }

    static String str(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
}
